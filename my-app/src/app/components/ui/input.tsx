"use client";

import React from "react";

type InputProps = React.InputHTMLAttributes<HTMLInputElement>;

export function Input({ className = "", ...props }: InputProps) {
  return (
    <input
      className={`w-full rounded-xl px-4 py-3 text-sm bg-[#121417] border border-white/10 text-zinc-100 placeholder:text-zinc-500 outline-none transition-colors duration-150 focus:border-amber-500/60 ${className}`}
      {...props}
    />
  );
}
