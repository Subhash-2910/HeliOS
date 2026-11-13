import { Toaster as SonnerToaster } from "sonner";

/** Sonner, styled with the §6.1 tokens. No grey shadow; state shows in the border. */
export function Toaster() {
  return (
    <SonnerToaster
      theme="dark"
      position="top-right"
      offset={88}
      toastOptions={{
        style: {
          background: "var(--bg-2)",
          border: "1px solid var(--line)",
          color: "var(--text)",
          fontFamily: "var(--font-sans)",
          fontSize: "14px",
          borderRadius: "var(--radius-card)",
          boxShadow: "none",
        },
        classNames: {
          description: "!text-text-dim",
          error: "!border-danger/60 [&_[data-title]]:font-mono [&_[data-title]]:text-danger",
          success: "!border-ok/60",
          warning: "!border-sun-orange/60",
        },
      }}
    />
  );
}
