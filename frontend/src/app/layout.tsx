// app/layout.tsx
// Root layout — wraps every page. Sets up fonts, global CSS, nav sidebar.

import type { Metadata } from "next";
import { Toaster } from "react-hot-toast";
import "./globals.css";

export const metadata: Metadata = {
  title: "MediRAG — Clinical Knowledge Assistant",
  description: "AI-powered RAG over medical literature. Ask questions, get cited answers.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=DM+Serif+Display:ital@0;1&family=DM+Sans:ital,opsz,wght@0,9..40,300;0,9..40,400;0,9..40,500;0,9..40,600;1,9..40,300&family=DM+Mono:wght@400;500&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="bg-base-950 text-slate-200 antialiased">
        <Toaster
          position="top-right"
          toastOptions={{
            style: {
              background: "#0d1829",
              color: "#e2e8f0",
              border: "1px solid #1e2d47",
              fontFamily: "DM Sans, sans-serif",
              fontSize: "14px",
            },
          }}
        />
        {children}
      </body>
    </html>
  );
}
