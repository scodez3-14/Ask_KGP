"use client";

import React from "react";

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "default" | "ghost" | "outline";
  size?: "default" | "sm" | "lg" | "icon";
  children: React.ReactNode;
}

export function Button({
  variant = "default",
  size = "default",
  className = "",
  children,
  ...props
}: ButtonProps) {
  const base =
    "inline-flex items-center justify-center rounded-lg font-medium transition-colors duration-150 focus:outline-none focus:ring-1 focus:ring-amber-400/50 disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer";

  const variants: Record<string, string> = {
    default: "bg-zinc-100 text-zinc-950 hover:bg-white",
    ghost: "bg-transparent hover:bg-white/[0.06] text-zinc-400 hover:text-zinc-100",
    outline: "border border-white/10 text-zinc-300 hover:bg-white/[0.05]",
  };

  const sizes: Record<string, string> = {
    default: "px-3.5 py-2 text-sm",
    sm: "px-2.5 py-1.5 text-xs",
    lg: "px-5 py-2.5 text-sm",
    icon: "p-2",
  };

  return (
    <button
      className={`${base} ${variants[variant]} ${sizes[size]} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}
