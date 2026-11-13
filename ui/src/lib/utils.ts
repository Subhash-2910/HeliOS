import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** shadcn/ui class helper. */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

/** Shared look for every chip: Barlow Condensed, uppercase, 8 px radius. */
export const chipBase =
  "inline-flex h-6 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-chip border px-2 font-label text-sm font-semibold uppercase leading-none tracking-[0.08em]";
