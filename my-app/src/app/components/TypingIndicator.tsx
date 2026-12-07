"use client";

import React from "react";

export function TypingIndicator() {
  return (
    <div className="py-4 border-t border-white/[0.06] flex items-center gap-3">
      <div className="size-6 rounded-md bg-amber-500/10 border border-amber-500/25 flex items-center justify-center shrink-0">
        <span className="size-1.5 rounded-full bg-amber-400 animate-pulse" />
      </div>
      <div className="flex items-center gap-3 text-xs text-zinc-400">
        <span>Retrieving MetaKGP graph &amp; auditing paths</span>
        <div className="typing-indicator">
          <span></span>
          <span></span>
          <span></span>
        </div>
      </div>
    </div>
  );
}
