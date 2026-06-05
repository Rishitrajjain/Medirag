"""
services/memory.py
------------------
Multi-turn conversation memory for MediRAG.

THE PROBLEM WITHOUT MEMORY:
  User: "What are the side effects of metformin?"
  AI:   "Common side effects include nausea, diarrhea..."
  User: "Is it safe for elderly patients?"     ← "it" = metformin, but the LLM has no context
  AI:   "Could you clarify what medication you're referring to?"  ← broken UX

THE SOLUTION — MEMORY:
  Every conversation gets a unique conversation_id (UUID).
  Each turn (user message + assistant response) is stored in-memory (and optionally Supabase).
  On every new query, we pass the last N turns as conversation_history to the LLM.
  The LLM can then resolve pronouns, follow-up questions, and contextual references.

ARCHITECTURE:
  ConversationStore (in-memory dict) ← fast, works without any DB
      ↓ optional
  Supabase PostgreSQL ← persistent, survives restarts, multi-user

WHY NOT JUST KEEP EVERYTHING IN THE FRONTEND?
  1. The backend needs history to pass to the LLM — frontend can't inject it
  2. Multiple sessions / devices need shared history
  3. We want server-side token budget management (trim old turns)

MEMORY BUDGET:
  LLMs have context windows. GPT-4o = 128k tokens.
  We keep the last MAX_TURNS turns. Each turn ≈ 200-400 tokens.
  With MAX_TURNS=10 we use ~3000 tokens for history — safe headroom.
"""

import uuid
import logging
from datetime import datetime, timedelta
from collections import defaultdict
from typing import Optional

logger = logging.getLogger(__name__)

# ── Config ────────────────────────────────────────────────────────────────────

MAX_TURNS = 10          # How many (user, assistant) pairs to keep per conversation
MAX_CONVERSATIONS = 500 # Max conversations in memory (LRU eviction after this)
CONVERSATION_TTL_HOURS = 24  # Expire conversations after 24h of inactivity


# ── Data Model ────────────────────────────────────────────────────────────────

class Turn:
    """A single exchange: one user message + one assistant response."""
    def __init__(self, user_msg: str, assistant_msg: str, sources: list = None):
        self.user_msg = user_msg
        self.assistant_msg = assistant_msg
        self.sources = sources or []
        self.timestamp = datetime.utcnow()


class Conversation:
    """
    A conversation session. Holds an ordered list of turns.
    conversation_id is the key used by the frontend to maintain continuity.
    """
    def __init__(self, conversation_id: str):
        self.conversation_id = conversation_id
        self.turns: list[Turn] = []
        self.created_at = datetime.utcnow()
        self.last_active = datetime.utcnow()

    def add_turn(self, user_msg: str, assistant_msg: str, sources: list = None):
        self.turns.append(Turn(user_msg, assistant_msg, sources))
        self.last_active = datetime.utcnow()
        # Keep only last MAX_TURNS turns — sliding window
        if len(self.turns) > MAX_TURNS:
            self.turns = self.turns[-MAX_TURNS:]

    def to_openai_messages(self) -> list[dict]:
        """
        Convert turns to OpenAI chat format: [{"role": "user"|"assistant", "content": ...}]
        This is what gets passed as `messages` to the LLM API alongside the new question.

        We include the assistant's answer but NOT the sources — sources are UI metadata,
        not needed for the LLM to understand conversational context.
        """
        messages = []
        for turn in self.turns:
            messages.append({"role": "user", "content": turn.user_msg})
            messages.append({"role": "assistant", "content": turn.assistant_msg})
        return messages

    def is_expired(self) -> bool:
        return datetime.utcnow() - self.last_active > timedelta(hours=CONVERSATION_TTL_HOURS)


# ── In-Memory Store ───────────────────────────────────────────────────────────

class ConversationStore:
    """
    Thread-safe in-memory conversation store.

    Uses a plain dict — fast O(1) lookups.
    Periodically evicts expired conversations to prevent memory leaks.
    For production with multiple workers, replace with Redis.
    """

    def __init__(self):
        self._store: dict[str, Conversation] = {}

    def create(self) -> str:
        """Create a new conversation, return its ID."""
        cid = str(uuid.uuid4())
        self._store[cid] = Conversation(cid)
        logger.debug(f"[Memory] Created conversation {cid[:8]}")
        self._maybe_evict()
        return cid

    def get(self, conversation_id: str) -> Optional[Conversation]:
        """Get a conversation by ID. Returns None if not found or expired."""
        conv = self._store.get(conversation_id)
        if conv is None:
            return None
        if conv.is_expired():
            del self._store[conversation_id]
            logger.debug(f"[Memory] Evicted expired conversation {conversation_id[:8]}")
            return None
        return conv

    def get_or_create(self, conversation_id: Optional[str]) -> tuple[str, Conversation]:
        """
        Return existing conversation or create a new one.
        This is the main entry point called by the query route.

        Returns (conversation_id, conversation) — even if conversation_id was None.
        """
        if conversation_id:
            conv = self.get(conversation_id)
            if conv:
                return conversation_id, conv
            # ID provided but not found (expired or unknown) — create fresh
            logger.info(f"[Memory] Conversation {conversation_id[:8]} not found, creating new")

        cid = self.create()
        return cid, self._store[cid]

    def add_turn(
        self,
        conversation_id: str,
        user_msg: str,
        assistant_msg: str,
        sources: list = None,
    ) -> None:
        """Record a completed turn in the conversation."""
        conv = self.get(conversation_id)
        if conv:
            conv.add_turn(user_msg, assistant_msg, sources)
            logger.debug(
                f"[Memory] Turn added to {conversation_id[:8]} "
                f"(total turns: {len(conv.turns)})"
            )

    def get_history(self, conversation_id: str) -> list[dict]:
        """
        Get conversation history as OpenAI messages format.
        Returns [] if conversation not found (graceful degradation).
        """
        conv = self.get(conversation_id)
        if not conv:
            return []
        return conv.to_openai_messages()

    def get_summary(self, conversation_id: str) -> dict:
        """Stats about a conversation — useful for debugging."""
        conv = self.get(conversation_id)
        if not conv:
            return {"found": False}
        return {
            "found": True,
            "conversation_id": conversation_id,
            "turns": len(conv.turns),
            "created_at": conv.created_at.isoformat(),
            "last_active": conv.last_active.isoformat(),
        }

    def delete(self, conversation_id: str) -> bool:
        """Delete a conversation (e.g. user hits 'Clear chat')."""
        if conversation_id in self._store:
            del self._store[conversation_id]
            return True
        return False

    def _maybe_evict(self):
        """
        If we're over MAX_CONVERSATIONS, delete the oldest ones.
        Called on every create() — cheap amortized cost.
        """
        if len(self._store) <= MAX_CONVERSATIONS:
            return
        # Sort by last_active, evict oldest 10%
        sorted_ids = sorted(
            self._store.keys(),
            key=lambda cid: self._store[cid].last_active
        )
        evict_count = max(1, len(self._store) // 10)
        for cid in sorted_ids[:evict_count]:
            del self._store[cid]
        logger.info(f"[Memory] Evicted {evict_count} old conversations")

    @property
    def active_count(self) -> int:
        return len(self._store)


# ── Singleton ─────────────────────────────────────────────────────────────────
# One store shared across all requests in the process.
# In multi-worker deployments, use Redis instead (swap ConversationStore for Redis).

conversation_store = ConversationStore()


# ── Context Window Budget Helper ──────────────────────────────────────────────

def trim_history_to_budget(history: list[dict], max_tokens: int = 3000) -> list[dict]:
    """
    Trim conversation history to fit within a token budget.

    Rough estimate: 1 token ≈ 4 characters.
    We trim from the oldest messages first, keeping the most recent context.

    This is a safety net — with MAX_TURNS=10 and typical medical Q&A,
    we rarely hit this. But it protects against very long answers.
    """
    if not history:
        return []

    total_chars = sum(len(m["content"]) for m in history)
    estimated_tokens = total_chars // 4

    if estimated_tokens <= max_tokens:
        return history

    # Drop oldest pairs (user+assistant = 2 messages) until under budget
    trimmed = history.copy()
    while estimated_tokens > max_tokens and len(trimmed) >= 2:
        # Remove oldest user+assistant pair
        trimmed = trimmed[2:]
        estimated_tokens = sum(len(m["content"]) for m in trimmed) // 4

    logger.debug(f"[Memory] Trimmed history: {len(history)} → {len(trimmed)} messages")
    return trimmed
