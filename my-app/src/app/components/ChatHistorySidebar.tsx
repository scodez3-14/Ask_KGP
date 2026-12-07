"use client";

import React from "react";
import { Plus, Trash2, BookOpen } from "lucide-react";

export interface ChatHistory {
  id: string;
  title: string;
  timestamp: string;
  preview: string;
}

interface ChatHistorySidebarProps {
  chats: ChatHistory[];
  activeChat: string;
  onSelectChat: (id: string) => void;
  onNewChat: () => void;
  onDeleteChat: (id: string) => void;
}

export function ChatHistorySidebar({
  chats,
  activeChat,
  onSelectChat,
  onNewChat,
  onDeleteChat,
}: ChatHistorySidebarProps) {
  return (
    <aside className="w-64 h-full bg-[#0e1013] border-r border-white/[0.07] flex flex-col shrink-0">
      {/* Brand Header */}
      <div className="px-4 py-4 border-b border-white/[0.07] flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="size-7 rounded-md bg-amber-500/15 border border-amber-500/30 flex items-center justify-center text-amber-400">
            <svg className="size-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
              <circle cx="6" cy="6" r="2.5" />
              <circle cx="18" cy="7" r="2.5" />
              <circle cx="12" cy="18" r="2.5" />
              <path d="M8.2 7.2L15.6 7M7.2 8.2L10.8 15.8M16.8 9.2L13.2 15.8" />
            </svg>
          </div>
          <div>
            <span className="text-sm font-semibold tracking-tight text-zinc-100 block leading-none">
              AskKGP
            </span>
            <span className="text-[10px] font-mono text-zinc-500">GraphMind</span>
          </div>
        </div>
        <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-white/[0.04] border border-white/[0.07] text-zinc-400">
          v2
        </span>
      </div>

      {/* New Chat Button */}
      <div className="p-3">
        <button
          onClick={onNewChat}
          className="w-full flex items-center justify-between px-3 py-2 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-zinc-200 text-xs font-medium transition-colors cursor-pointer"
        >
          <span className="flex items-center gap-2">
            <Plus className="size-3.5 text-amber-400" />
            New inquiry
          </span>
          <span className="text-[10px] font-mono text-zinc-500">⌘N</span>
        </button>
      </div>

      {/* Session List */}
      <div className="px-3 pb-1.5">
        <p className="text-[10px] font-mono uppercase tracking-wider text-zinc-500 px-1">
          History
        </p>
      </div>
      <div className="flex-1 overflow-y-auto px-2 space-y-0.5">
        {chats.map((chat) => {
          const isActive = activeChat === chat.id;
          return (
            <div
              key={chat.id}
              onClick={() => onSelectChat(chat.id)}
              className={`group relative flex items-center gap-2 px-2.5 py-2 rounded-lg cursor-pointer transition-colors ${
                isActive
                  ? "bg-white/[0.07] text-zinc-100"
                  : "text-zinc-400 hover:bg-white/[0.03] hover:text-zinc-200"
              }`}
            >
              {isActive && (
                <span className="absolute left-0 top-1.5 bottom-1.5 w-0.5 rounded-full bg-amber-400" />
              )}
              <div className="min-w-0 flex-1 pl-1">
                <p className="text-xs font-medium truncate">{chat.title}</p>
                <p className="text-[10px] text-zinc-500 truncate mt-0.5">
                  {chat.preview}
                </p>
              </div>
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onDeleteChat(chat.id);
                }}
                aria-label="Delete chat"
                className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-red-500/15 text-zinc-500 hover:text-red-400 transition-all cursor-pointer"
              >
                <Trash2 className="size-3" />
              </button>
            </div>
          );
        })}
      </div>

      {/* Corpus Footer */}
      <div className="p-3 border-t border-white/[0.07]">
        <a
          href="https://wiki.metakgp.org"
          target="_blank"
          rel="noopener noreferrer"
          className="flex items-center gap-2 px-2.5 py-2 rounded-lg bg-white/[0.02] hover:bg-white/[0.05] border border-white/[0.05] transition-colors"
        >
          <BookOpen className="size-3.5 text-amber-400 shrink-0" />
          <div className="min-w-0">
            <p className="text-[11px] font-medium text-zinc-300 truncate">
              wiki.metakgp.org
            </p>
            <p className="text-[10px] font-mono text-zinc-500">
              Strict source corpus
            </p>
          </div>
        </a>
      </div>
    </aside>
  );
}
