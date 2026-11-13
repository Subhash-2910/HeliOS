import { ArrowCounterClockwise, Flask, type Icon, MagnifyingGlass, Palette, Play } from "@phosphor-icons/react";
import { Command } from "cmdk";
import { motion } from "framer-motion";
import type { ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { ALL_SCREENS } from "@/components/shell/nav";
import { playDemo, useMotionSettings } from "@/lib/store";
import { DURATION, EASE, secs } from "@/theme/motion";

/** Dialog entrance: the backdrop fades, the panel fades and settles from 0.98. */
const PANEL_FROM = 0.98;

const RESET_COMMAND = "python helios.py reset";

const GROUP_CLASS =
  "[&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pb-1 [&_[cmdk-group-heading]]:pt-2 [&_[cmdk-group-heading]]:font-label [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-semibold [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-[0.1em] [&_[cmdk-group-heading]]:text-text-dim";

function Item({
  icon: IconComponent,
  label,
  hint,
  keywords,
  onSelect,
}: {
  icon: Icon;
  label: string;
  hint?: ReactNode;
  keywords?: string[];
  onSelect: () => void;
}) {
  return (
    <Command.Item
      value={label}
      {...(keywords ? { keywords } : {})}
      onSelect={onSelect}
      className="flex h-10 cursor-pointer items-center gap-3 rounded-chip px-3 text-base text-text data-[selected=true]:bg-bg-2 data-[selected=true]:text-sun-gold"
    >
      <IconComponent size={18} aria-hidden="true" />
      <span className="min-w-0 flex-1 truncate">{label}</span>
      {hint !== undefined ? <span className="font-mono text-xs text-text-dim">{hint}</span> : null}
    </Command.Item>
  );
}

export interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
}

/** Ctrl/Cmd+K: go to a screen, replay the demo (dev builds), find the reset command. */
export function CommandPalette({ open, onClose }: CommandPaletteProps) {
  const navigate = useNavigate();
  const { reduced } = useMotionSettings();
  if (!open) return null;
  const enter = { duration: secs(reduced ? DURATION.reducedFade : DURATION.dialogIn), ease: EASE.out };

  function go(path: string) {
    onClose();
    void navigate(path);
  }

  function startDemo() {
    onClose();
    playDemo().then(
      () => toast("Demo replay started", { description: "Events arrive over the WebSocket." }),
      () => undefined, // api.ts already showed the error toast with its code.
    );
  }

  async function showReset() {
    onClose();
    let copied = false;
    try {
      await navigator.clipboard.writeText(RESET_COMMAND);
      copied = true;
    } catch {
      // Clipboard blocked: the toast still shows the command.
    }
    toast("Reset runs from the terminal", {
      description: copied ? `${RESET_COMMAND} (copied)` : RESET_COMMAND,
    });
  }

  return (
    <motion.div
      className="fixed inset-0 z-50 flex items-start justify-center bg-bg-0/70 pt-[16vh]"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={enter}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <motion.div
        className="w-[560px] max-w-[calc(100vw-48px)]"
        initial={reduced ? false : { scale: PANEL_FROM, y: -4 }}
        animate={{ scale: 1, y: 0 }}
        transition={enter}
      >
      <Command
        label="Command palette"
        loop
        onKeyDown={(event) => {
          if (event.key === "Escape") {
            event.preventDefault();
            onClose();
          }
        }}
        className="w-full overflow-hidden rounded-overlay border border-line bg-bg-1"
      >
        <div className="flex items-center gap-3 border-b border-line px-4 text-text-dim">
          <MagnifyingGlass size={18} weight="bold" aria-hidden="true" />
          <Command.Input
            autoFocus
            placeholder="Go to a screen or run a command"
            className="h-12 min-w-0 flex-1 border-0 bg-transparent font-sans text-base text-text outline-none placeholder:text-text-dim"
          />
          <kbd className="rounded-[4px] border border-line bg-bg-2 px-1.5 font-mono text-xs">Esc</kbd>
        </div>

        <Command.List className="max-h-[344px] overflow-y-auto p-2">
          <Command.Empty className="px-3 py-6 text-center text-sm text-text-dim">
            Nothing matches.
          </Command.Empty>

          <Command.Group heading="Go to" className={GROUP_CLASS}>
            {ALL_SCREENS.map((screen) => (
              <Item key={screen.id} icon={screen.icon} label={screen.label} onSelect={() => go(screen.path)} />
            ))}
          </Command.Group>

          {import.meta.env.DEV ? (
            <Command.Group heading="Dev" className={GROUP_CLASS}>
              <Item
                icon={Play}
                label="Play demo"
                hint="stub replay"
                keywords={["replay", "start"]}
                onSelect={startDemo}
              />
              <Item icon={Flask} label="Motion lab" onSelect={() => go("/lab")} />
              <Item icon={Palette} label="Styleguide" onSelect={() => go("/styleguide")} />
            </Command.Group>
          ) : null}

          <Command.Group heading="Help" className={GROUP_CLASS}>
            <Item
              icon={ArrowCounterClockwise}
              label="Reset"
              hint={RESET_COMMAND}
              keywords={["restore", "seed", "terminal"]}
              onSelect={() => void showReset()}
            />
          </Command.Group>
        </Command.List>
      </Command>
      </motion.div>
    </motion.div>
  );
}
