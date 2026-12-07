"use client";

import { useState, useRef, useEffect } from "react";
import { ArrowUp, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { ChatMessage } from "@/app/components/ChatMessage";
import { TypingIndicator } from "@/app/components/TypingIndicator";
import {
  ChatHistorySidebar,
  ChatHistory,
} from "@/app/components/ChatHistorySidebar";
import { Button } from "@/app/components/ui/button";
import { Input } from "@/app/components/ui/input";
import type { ChatSession, Message } from "@/types/chat";

const BACKEND_URL = process.env.NEXT_PUBLIC_BACKEND_URL || "http://localhost:8000";
const STORAGE_KEY = "askkgp_chat_sessions_v2";

const STARTER_PROMPTS = [
  {
    tag: "Societies · Temporal",
    question: "Who are the current governors of the Technology Literary Society?",
  },
  {
    tag: "Cross-Page · Graph",
    question: "What is Kshitij and how is it connected to Spring Fest?",
  },
  {
    tag: "Research · Facts",
    question: "Tell me about the Autonomous Ground Vehicle (AGV) research group.",
  },
  {
    tag: "MoE · Guardrail Test",
    question: "Who won the Nobel Prize in Physics in 2025?",
  },
];

function createInitialSession(): ChatSession {
  return {
    id: "default-1",
    title: "New inquiry",
    timestamp: "Just now",
    preview: "wiki.metakgp.org",
    messages: [],
  };
}

export default function App() {
  const [sessions, setSessions] = useState<ChatSession[]>([createInitialSession()]);
  const [activeChatId, setActiveChatId] = useState<string>("default-1");
  const [inputValue, setInputValue] = useState("");
  const [isTyping, setIsTyping] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [backendStatus, setBackendStatus] = useState<{ online: boolean; vectors?: number | null }>({
    online: false,
  });
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved) as ChatSession[];
        if (Array.isArray(parsed) && parsed.length > 0) {
          setSessions(parsed);
          setActiveChatId(parsed[0].id);
        }
      }
    } catch {
      // Ignore malformed cache
    }
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(sessions));
    } catch {
      // Ignore quota errors
    }
  }, [sessions]);

  useEffect(() => {
    let active = true;
    const checkHealth = async () => {
      try {
        const res = await fetch(`${BACKEND_URL}/health`, { cache: "no-store" });
        if (!res.ok) throw new Error("not ok");
        const data = await res.json();
        if (active) {
          setBackendStatus({ online: data.status === "ok", vectors: data.vectors });
        }
      } catch {
        if (active) {
          setBackendStatus({ online: false });
        }
      }
    };
    checkHealth();
    const timer = setInterval(checkHealth, 30000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  const currentSession = sessions.find((s) => s.id === activeChatId) || sessions[0];
  const messages = currentSession?.messages || [];

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, isTyping]);

  const handleSend = async (overrideQuestion?: string) => {
    const userMessage = (overrideQuestion || inputValue).trim();
    if (!userMessage || isTyping || !currentSession) return;

    const targetChatId = currentSession.id;
    const nowTime = new Date().toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
    });

    const newMessage: Message = {
      id: Date.now().toString(),
      text: userMessage,
      isUser: true,
      timestamp: nowTime,
    };

    setSessions((prev) =>
      prev.map((s) =>
        s.id === targetChatId
          ? {
              ...s,
              title: s.title === "New inquiry" ? userMessage.slice(0, 42) : s.title,
              preview: userMessage,
              timestamp: nowTime,
              messages: [...s.messages, newMessage],
            }
          : s
      )
    );

    setInputValue("");
    setIsTyping(true);

    try {
      const response = await fetch(`${BACKEND_URL}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: userMessage }),
      });

      const data = await response.json();

      const botResponse: Message = {
        id: (Date.now() + 1).toString(),
        text: data.answer || "I couldn't generate an answer.",
        isUser: false,
        timestamp: new Date().toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
        }),
        sources: data.sources,
        status: data.status,
        reasoningSteps: data.reasoning_steps,
        paths: data.paths,
        graph: data.graph,
      };

      setSessions((prev) =>
        prev.map((s) =>
          s.id === targetChatId ? { ...s, messages: [...s.messages, botResponse] } : s
        )
      );
      setBackendStatus((prev) => ({ ...prev, online: true }));
    } catch (error) {
      console.error("Connection Error:", error);
      const errorMessage: Message = {
        id: (Date.now() + 1).toString(),
        text: "Unable to reach the Flask backend on port 8000. Start `python3 main.py` inside `backend/` and retry.",
        isUser: false,
        timestamp: new Date().toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
        }),
        status: "ERROR",
      };
      setSessions((prev) =>
        prev.map((s) =>
          s.id === targetChatId ? { ...s, messages: [...s.messages, errorMessage] } : s
        )
      );
      setBackendStatus({ online: false });
    } finally {
      setIsTyping(false);
    }
  };

  const handleNewChat = () => {
    const id = Date.now().toString();
    const newSession: ChatSession = {
      id,
      title: "New inquiry",
      timestamp: "Just now",
      preview: "wiki.metakgp.org",
      messages: [],
    };
    setSessions((prev) => [newSession, ...prev]);
    setActiveChatId(id);
  };

  const handleSelectChat = (id: string) => {
    setActiveChatId(id);
  };

  const handleDeleteChat = (id: string) => {
    setSessions((prev) => {
      const remaining = prev.filter((c) => c.id !== id);
      if (remaining.length === 0) {
        const fresh = createInitialSession();
        setActiveChatId(fresh.id);
        return [fresh];
      }
      if (activeChatId === id) {
        setActiveChatId(remaining[0].id);
      }
      return remaining;
    });
  };

  const chatHistories: ChatHistory[] = sessions.map((s) => ({
    id: s.id,
    title: s.title,
    timestamp: s.timestamp,
    preview: s.preview,
  }));

  const isEmpty = messages.length === 0;

  return (
    <div id="app-root" className="flex h-screen bg-[#0b0c0e] text-zinc-100 overflow-hidden">
      {sidebarOpen && (
        <ChatHistorySidebar
          chats={chatHistories}
          activeChat={currentSession?.id || ""}
          onSelectChat={handleSelectChat}
          onNewChat={handleNewChat}
          onDeleteChat={handleDeleteChat}
        />
      )}

      <div className="flex-1 flex flex-col min-w-0 h-full">
        {/* Top Bar */}
        <header className="h-13 border-b border-white/[0.07] bg-[#0b0c0e] px-5 flex items-center justify-between shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <Button
              onClick={() => setSidebarOpen(!sidebarOpen)}
              variant="ghost"
              size="icon"
              aria-label="Toggle sidebar"
            >
              {sidebarOpen ? (
                <PanelLeftClose className="size-4" />
              ) : (
                <PanelLeftOpen className="size-4" />
              )}
            </Button>
            <div className="h-4 w-px bg-white/10" />
            <span className="text-xs font-medium text-zinc-300 truncate">
              {currentSession?.title || "New inquiry"}
            </span>
          </div>

          <div className="flex items-center gap-2 px-2.5 py-1 rounded-md bg-[#121417] border border-white/[0.07]">
            <span
              className={`size-1.5 rounded-full ${
                backendStatus.online ? "bg-emerald-400" : "bg-red-400"
              }`}
            />
            <span className="text-[11px] font-mono text-zinc-400">
              {backendStatus.online
                ? backendStatus.vectors
                  ? `index ready · ${backendStatus.vectors.toLocaleString()} chunks`
                  : "api online"
                : "backend offline"}
            </span>
          </div>
        </header>

        {/* Main Workspace */}
        <main className="flex-1 overflow-y-auto px-5 sm:px-8">
          <div className="max-w-3xl mx-auto h-full">
            {isEmpty ? (
              <div className="h-full flex flex-col justify-center py-10 space-y-8">
                <div className="space-y-3">
                  <p className="text-[11px] font-mono uppercase tracking-[0.18em] text-amber-400">
                    IIT Kharagpur Knowledge Engine
                  </p>
                  <h1 className="font-serif text-3xl sm:text-4xl font-normal tracking-tight text-zinc-50 leading-tight">
                    Verified answers from MetaKGP.
                  </h1>
                  <p className="text-sm text-zinc-400 max-w-xl leading-relaxed">
                    Every query builds a directed Graph of Thoughts across scraped{" "}
                    <span className="font-mono text-zinc-300">wiki.metakgp.org</span> pages
                    and passes three independent MoE checks before an answer is shown.
                  </p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {STARTER_PROMPTS.map((item) => (
                    <button
                      key={item.question}
                      onClick={() => handleSend(item.question)}
                      className="text-left p-3.5 rounded-xl bg-[#121417] hover:bg-[#171a1f] border border-white/[0.07] hover:border-amber-500/35 transition-colors cursor-pointer group"
                    >
                      <span className="block text-[10px] font-mono uppercase tracking-wider text-zinc-500 group-hover:text-amber-400 transition-colors">
                        {item.tag}
                      </span>
                      <span className="block text-xs sm:text-[13px] text-zinc-200 mt-1.5 leading-snug">
                        {item.question}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="py-6 space-y-2">
                {messages.map((message) => (
                  <ChatMessage
                    key={message.id}
                    message={message.text}
                    isUser={message.isUser}
                    timestamp={message.timestamp}
                    sources={message.sources}
                    status={message.status}
                    reasoningSteps={message.reasoningSteps}
                    paths={message.paths}
                    graph={message.graph}
                  />
                ))}
                {isTyping && <TypingIndicator />}
                <div ref={messagesEndRef} />
              </div>
            )}
          </div>
        </main>

        {/* Bottom Composer */}
        <footer className="border-t border-white/[0.07] bg-[#0b0c0e] px-5 sm:px-8 py-4 shrink-0">
          <div className="max-w-3xl mx-auto">
            <div className="relative flex items-center gap-2">
              <Input
                id="chat-input"
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && handleSend()}
                placeholder="Ask about halls, societies, fests, or people on MetaKGP..."
                className="pr-12 py-3.5"
                disabled={isTyping}
              />
              <Button
                id="send-button"
                onClick={() => handleSend()}
                disabled={!inputValue.trim() || isTyping}
                size="icon"
                aria-label="Send query"
                className="absolute right-2 size-8 rounded-lg"
              >
                <ArrowUp className="size-4" />
              </Button>
            </div>
            <div className="flex items-center justify-between mt-2 px-1 text-[10px] font-mono text-zinc-500">
              <span>Source Matcher · Hallucination Hunter · Logic Expert</span>
              <span>Strict wiki.metakgp.org grounding</span>
            </div>
          </div>
        </footer>
      </div>
    </div>
  );
}
