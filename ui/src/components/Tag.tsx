import type { ReactNode } from "react";
import { chipBase, cn } from "@/lib/utils";

export type TagTone = "neutral" | "gold" | "ember" | "danger" | "ok" | "cyan" | "violet" | "pink";

const TONE: Record<TagTone, string> = {
  neutral: "border-line bg-bg-2 text-text-dim",
  gold: "border-sun-gold/50 bg-sun-gold/10 text-sun-gold",
  ember: "border-sun-orange/50 bg-sun-orange/10 text-sun-orange",
  danger: "border-danger/50 bg-danger/10 text-danger",
  ok: "border-ok/50 bg-ok/10 text-ok",
  cyan: "border-cyan/50 bg-cyan/10 text-cyan",
  violet: "border-violet/50 bg-violet/10 text-violet",
  pink: "border-sun-pink/50 bg-sun-pink/10 text-sun-pink",
};

export interface TagProps {
  tone?: TagTone;
  children: ReactNode;
  className?: string;
}

/** A plain status chip (trust, status, decision). Text comes from the API. */
export function Tag({ tone = "neutral", children, className }: TagProps) {
  return <span className={cn(chipBase, TONE[tone], className)}>{children}</span>;
}
