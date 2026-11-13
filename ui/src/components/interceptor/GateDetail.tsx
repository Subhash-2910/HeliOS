import { ArrowRight, CaretDown, Database, FileText, Key, PaperPlaneTilt, ShieldWarning, Warning } from "@phosphor-icons/react";
import type { Icon } from "@phosphor-icons/react";
import { Fragment, type ReactNode, useState } from "react";
import type { ActionEffect, FlowStep, FlowStepKind, GateAction, GateIndicator } from "@contracts/schemas";
import { BigNumber } from "@/components/BigNumber";
import { ErrorState } from "@/components/ErrorState";
import { CATEGORY_ICON, STATUS_TONE } from "@/components/interceptor/gateLook";
import { Facts, PaneSection } from "@/components/shell/TwoPane";
import { Tag } from "@/components/Tag";
import { Button } from "@/components/ui/button";
import { formatBytes, formatNumber, formatTime, middleTruncate } from "@/lib/format";
import {
  CATEGORY_LABEL,
  commandOf,
  flagsOf,
  hostOf,
  looksProtected,
  pathOf,
  programOf,
  rawCall,
  STATUS_LABEL,
  useGateStore,
} from "@/lib/gate";
import { useProposalStore } from "@/lib/store";
import { cn } from "@/lib/utils";

/** What each flag means, in plain words (contracts/risk.md, "Gate indicators"). */
export const FLAG_TEXT: Record<GateIndicator, string> = {
  MASS_DELETE: "Deletes many files at once",
  PROTECTED_PATH: "Touches a protected path",
  OUTSIDE_PROJECT: "Reaches outside the project folder",
  DESTRUCTIVE_INFRA: "Destroys infrastructure",
  HISTORY_REWRITE: "Rewrites shared history",
  REMOTE_CODE: "Runs downloaded code",
  TOO_COMPLEX: "Too complex to check",
  SECRET_IN_EGRESS: "A secret is in the outgoing data",
  PII_IN_EGRESS: "Personal data is in the outgoing data",
  UNKNOWN_DOMAIN: "Sends to a site that is not on the allowed list",
  DATA_IN_URL: "Data is hidden in a web address",
  LEAK_CHAIN: "Read untrusted content and secrets, then tried to send data out",
  POISONED_TOOL: "The tool's description carries hidden instructions",
  TOOL_CHANGED: "The tool changed since it was approved",
  SENSITIVE_READ: "Reads sensitive data",
  UNTRUSTED_READ: "Reads untrusted content",
  CUSTOM_RULE: "Matches a rule your team added",
  HELIOS_SELF: "Tries to change HeliOS itself",
};

/** Labels for the counts the API sends; any other key is shown under its own name. */
const COUNT_LABEL: Record<string, string> = {
  files: "Files",
  bytes: "Size",
  rows: "Direct rows",
  linked: "Linked rows",
  hosts: "Hosts",
  secrets: "Secrets",
  findings: "Findings",
};

export function Flags({ flags }: { flags: GateIndicator[] }) {
  if (flags.length === 0) return null;
  return (
    <ul className="m-0 flex list-none flex-col gap-1.5 p-0" aria-label="Why HeliOS stepped in">
      {flags.map((flag) => (
        <li key={flag} className="flex items-start gap-2 text-sm text-text">
          <Warning size={16} weight="fill" className="mt-0.5 shrink-0 text-sun-orange" aria-hidden="true" />
          <span>
            {FLAG_TEXT[flag]} <span className="font-mono text-xs text-text-dim">{flag}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

/** The numbers of an effect, big and first. Every value is the API's. */
export function Counts({ counts }: { counts: Record<string, number> }) {
  const entries = Object.entries(counts);
  if (entries.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-px overflow-hidden rounded-card border border-line bg-line">
      {entries.map(([key, value]) => (
        <div key={key} className="min-w-28 flex-1 bg-bg-1 px-4 py-3" data-count={key}>
          {key === "bytes" ? (
            <div>
              <p className="m-0 font-display text-xl font-medium tabular-nums text-text">{formatBytes(value)}</p>
              <p className="m-0 font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim">
                {COUNT_LABEL[key]}
              </p>
            </div>
          ) : (
            <BigNumber value={value} label={COUNT_LABEL[key] ?? key.replaceAll("_", " ")} size="md" reveal={false} />
          )}
        </div>
      ))}
    </div>
  );
}

function ItemList({
  effect,
  label,
  highlight,
}: {
  effect: ActionEffect;
  label: string;
  /** Rows to show in the danger colour. */
  highlight?: (item: string) => boolean;
}) {
  if (effect.items.length === 0) return null;
  return (
    <div>
      <p className="m-0 mb-1 font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim">
        {label} <span className="font-mono tabular-nums">{formatNumber(effect.items.length)}</span>
        {effect.truncated ? " shown, there are more" : ""}
      </p>
      <ul className="m-0 max-h-48 list-none overflow-y-auto rounded-chip border border-line bg-bg-0 p-0 font-mono text-sm">
        {effect.items.map((item, index) => {
          const marked = highlight?.(item) ?? false;
          return (
            <li
              key={`${index}:${item}`}
              data-protected={marked ? "true" : undefined}
              className={cn(
                "flex items-center gap-2 border-b border-line/60 px-3 py-1 last:border-b-0",
                marked ? "bg-danger/10 text-danger" : "text-text",
              )}
            >
              <span className="min-w-0 flex-1 truncate" title={item}>
                {item}
              </span>
              {marked ? <span className="shrink-0 font-label text-xs font-semibold uppercase">Protected</span> : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function FilesCard({ action }: { action: GateAction }) {
  const { effect, flags } = action.verdict;
  const path = pathOf(action.request);
  const hasProtected = flags.includes("PROTECTED_PATH");
  return (
    <>
      {effect ? <Counts counts={effect.counts} /> : null}
      {effect ? (
        <ItemList effect={effect} label="Paths" highlight={looksProtected} />
      ) : path ? (
        <p
          className={cn(
            "m-0 truncate rounded-chip border px-3 py-2 font-mono text-sm",
            hasProtected ? "border-danger/40 bg-danger/10 text-danger" : "border-line bg-bg-0 text-text",
          )}
          title={path}
          data-protected={hasProtected ? "true" : undefined}
        >
          {path}
        </p>
      ) : null}
    </>
  );
}

function ShellCard({ action }: { action: GateAction }) {
  const { effect } = action.verdict;
  const command = commandOf(action.request);
  const program = command ? programOf(command) : null;
  const flags = command ? flagsOf(command) : [];
  return (
    <>
      {effect ? <Counts counts={effect.counts} /> : null}
      {program ? (
        <div className="flex flex-wrap items-center gap-2 text-sm text-text-dim">
          <span>Runs</span>
          <Tag tone="cyan" className="normal-case tracking-normal">
            <span className="font-mono">{program}</span>
          </Tag>
          {flags.length > 0 ? <span>with</span> : null}
          {flags.map((flag) => (
            <Tag key={flag} className="normal-case tracking-normal">
              <span className="font-mono">{flag}</span>
            </Tag>
          ))}
        </div>
      ) : null}
      {effect ? <ItemList effect={effect} label="Touches" highlight={looksProtected} /> : null}
    </>
  );
}

const STEP_LOOK: Record<FlowStepKind, { label: string; icon: Icon; tone: string }> = {
  untrusted_in: { label: "Read untrusted content", icon: FileText, tone: "border-sun-pink/50 bg-sun-pink/10 text-sun-pink" },
  sensitive_in: { label: "Read secrets", icon: Key, tone: "border-sun-orange/50 bg-sun-orange/10 text-sun-orange" },
  egress: { label: "Tried to send out", icon: PaperPlaneTilt, tone: "border-danger/60 bg-danger/10 text-danger" },
};

/** "/sandbox/shop-api/README.md" -> "README.md"; an egress step shows its host. */
function stepName(step: FlowStep): string {
  if (step.kind === "egress") return hostOf(step.ref);
  return step.ref.split("/").filter(Boolean).pop() ?? step.ref;
}

/** The leak, as linked steps: what was read, then where it would have gone. */
function FlowSteps({ steps }: { steps: FlowStep[] }) {
  return (
    <ol className="m-0 flex list-none flex-wrap items-stretch gap-2 p-0" aria-label="How the data would have travelled">
      {steps.map((step, index) => {
        const look = STEP_LOOK[step.kind];
        const StepIcon = look.icon;
        return (
          <Fragment key={`${index}:${step.kind}:${step.ref}`}>
            {index > 0 ? (
              <li className="flex items-center text-text-dim" aria-hidden="true">
                <ArrowRight size={18} weight="bold" />
              </li>
            ) : null}
            <li
              data-flow-step={step.kind}
              className={cn("flex min-w-32 flex-1 flex-col gap-1 rounded-card border px-3 py-2", look.tone)}
              title={step.ref}
            >
              <span className="flex items-center gap-1.5 font-label text-xs font-semibold uppercase tracking-[0.08em]">
                <StepIcon size={14} weight="bold" aria-hidden="true" />
                {look.label}
              </span>
              <span className="truncate font-mono text-base font-medium text-text">{stepName(step)}</span>
              <span className="font-mono text-xs tabular-nums text-text-dim">{formatTime(step.at)}</span>
            </li>
          </Fragment>
        );
      })}
    </ol>
  );
}

function LeakCard({ action }: { action: GateAction }) {
  const { effect, flow, decision, flags } = action.verdict;
  const secret = flags.includes("SECRET_IN_EGRESS") || flags.includes("LEAK_CHAIN");
  const blocked = decision === "block";
  return (
    <>
      <div
        role={blocked ? "alert" : undefined}
        className={cn(
          "flex items-start gap-3 rounded-card border px-4 py-3",
          blocked ? "border-danger/60 bg-danger/10" : "border-sun-orange/50 bg-sun-orange/10",
        )}
      >
        <ShieldWarning
          size={32}
          weight="fill"
          className={cn("mt-0.5 shrink-0", blocked ? "text-danger" : "text-sun-orange")}
          aria-hidden="true"
        />
        <div className="min-w-0">
          <p className="m-0 font-display text-xl font-medium leading-tight text-text">
            {blocked
              ? `Blocked: this would send your ${secret ? "secrets" : "data"} out`
              : "Held: this would send data out"}
          </p>
          <p className="m-0 mt-1 text-sm text-text-dim">
            {blocked ? "Nothing left the machine. No approval can override this." : "Nothing leaves until a person signs."}
          </p>
        </div>
      </div>
      {flow && flow.steps.length > 0 ? <FlowSteps steps={flow.steps} /> : null}
      <p className="m-0 text-base text-text">{action.verdict.summary}</p>
      {effect ? <Counts counts={effect.counts} /> : null}
      {effect ? <ItemList effect={effect} label="What would have left (masked)" /> : null}
    </>
  );
}

function McpCard({ action }: { action: GateAction }) {
  const { effect, flags } = action.verdict;
  const poisoned = flags.includes("POISONED_TOOL");
  const changed = flags.includes("TOOL_CHANGED");
  return (
    <>
      <div className="flex flex-wrap items-center gap-2 text-sm text-text-dim">
        <span>Tool</span>
        <Tag tone="cyan" className="normal-case tracking-normal">
          <span className="font-mono">{action.request.tool}</span>
        </Tag>
      </div>
      {poisoned ? (
        <div className="rounded-card border border-danger/60 bg-danger/10 px-4 py-3" data-mcp="poisoned">
          <p className="m-0 font-display text-lg font-medium text-text">Poisoned tool</p>
          <p className="m-0 mt-1 text-sm text-text">
            The description of this tool hides instructions meant for the agent, not for you. HeliOS hides the tool and
            blocks every call to it.
          </p>
        </div>
      ) : null}
      {changed ? (
        <div className="rounded-card border border-sun-orange/50 bg-sun-orange/10 px-4 py-3" data-mcp="changed">
          <p className="m-0 font-display text-lg font-medium text-text">Changed since approved</p>
          <p className="m-0 mt-1 text-sm text-text">
            This tool is not the one that was approved: its definition is different now. Every call waits for a person
            until it is approved again.
          </p>
        </div>
      ) : null}
      {effect ? <Counts counts={effect.counts} /> : null}
      {effect && effect.items.length > 0 ? (
        <div>
          <p className="m-0 mb-1 font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim">
            {poisoned ? "Matched text" : "Details"}
          </p>
          <ul className="m-0 flex list-none flex-col gap-1 p-0">
            {effect.items.map((item, index) => (
              <li key={`${index}:${item}`}>
                <mark className="rounded-chip bg-danger/20 px-1.5 py-0.5 font-mono text-sm text-text">{item}</mark>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </>
  );
}

function SqlCard({ action }: { action: GateAction }) {
  const { effect, proposal_id: proposalId } = action.verdict;
  const known = useProposalStore((s) => (proposalId ? s.byId[proposalId] !== undefined : false));
  const load = useProposalStore((s) => s.load);
  const openOverlay = useProposalStore((s) => s.openOverlay);
  const [busy, setBusy] = useState(false);

  async function open() {
    if (proposalId === null || busy) return;
    setBusy(true);
    try {
      // The freeze overlay reads the proposal from the store; fetch it if this tab never saw it.
      if (!known) await load(proposalId);
      openOverlay(proposalId);
    } catch {
      // api.ts has already shown the error toast.
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {effect ? <Counts counts={effect.counts} /> : null}
      {effect ? <ItemList effect={effect} label="Tables" /> : null}
      {proposalId ? (
        <div className="flex flex-wrap items-center gap-3">
          <Button variant={action.status === "held" ? "primary" : "secondary"} size="sm" disabled={busy} onClick={() => void open()}>
            <Database size={14} weight="fill" aria-hidden="true" />
            {action.status === "held" ? "Review and sign" : "Open the Eye of Helios report"}
          </Button>
          <span className="text-sm text-text-dim">Opens the freeze screen: rows, linked records, safer alternative.</span>
        </div>
      ) : null}
    </>
  );
}

export function CategoryBody({ action }: { action: GateAction }): ReactNode {
  switch (action.verdict.category) {
    case "files":
      return <FilesCard action={action} />;
    case "shell":
      return <ShellCard action={action} />;
    case "leak":
      return <LeakCard action={action} />;
    case "mcp_tool":
      return <McpCard action={action} />;
    case "sql":
      return <SqlCard action={action} />;
    case "other":
      return action.verdict.effect ? <Counts counts={action.verdict.effect.counts} /> : null;
  }
}

/** The detail card for one gate action: plain words and numbers first, the raw call behind "details". */
export function GateDetail({ action }: { action: GateAction }) {
  const { verdict, request } = action;
  const refusal = useGateStore((s) => s.refusals[verdict.action_id] ?? null);
  const signature = useGateStore((s) => s.signatures[verdict.action_id] ?? null);
  const [open, setOpen] = useState(false);
  const CategoryIcon = CATEGORY_ICON[verdict.category];

  return (
    <article data-testid="gate-detail" data-category={verdict.category} data-status={action.status}>
      <div className="flex flex-col gap-4 border-b border-line p-4">
        <div className="flex flex-wrap items-center gap-2">
          <Tag tone={STATUS_TONE[action.status]}>{STATUS_LABEL[action.status]}</Tag>
          <span className="inline-flex items-center gap-1.5 font-label text-sm font-semibold uppercase tracking-[0.08em] text-text-dim">
            <CategoryIcon size={16} aria-hidden="true" />
            {CATEGORY_LABEL[verdict.category]}
          </span>
          <span className="ml-auto truncate text-sm text-text-dim">
            {request.agent.name} · {formatTime(action.created_at)}
          </span>
        </div>
        {/* The leak card carries its own headline; its summary sits under that. */}
        {verdict.category === "leak" ? null : (
          <p className="m-0 font-display text-xl font-medium leading-snug text-text">{verdict.summary}</p>
        )}
        {refusal ? <ErrorState code={refusal.code} message={refusal.message} /> : null}
        <CategoryBody action={action} />
        <Flags flags={verdict.flags} />
      </div>

      <div className="border-b border-line">
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((value) => !value)}
          className="flex w-full cursor-pointer items-center gap-2 px-4 py-2.5 text-left font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim hover:text-text"
        >
          <CaretDown size={14} weight="bold" className={cn("transition-transform", open ? "" : "-rotate-90")} aria-hidden="true" />
          Details
        </button>
        {open ? (
          <pre
            data-testid="gate-raw"
            className="m-0 mx-4 mb-3 max-h-48 overflow-auto whitespace-pre-wrap break-all rounded-chip border border-line bg-bg-0 px-3 py-2 font-mono text-sm leading-6 text-text"
          >
            {rawCall(request)}
          </pre>
        ) : null}
      </div>

      {open ? (
        <PaneSection title="Record">
          <Facts
            items={[
              { label: "Action", value: <span className="font-mono">{verdict.action_id}</span> },
              { label: "Tool", value: <span className="font-mono">{request.tool}</span> },
              { label: "Kind", value: request.kind.replaceAll("_", " ") },
              { label: "Session", value: <span className="font-mono">{request.session_ref}</span> },
              ...(request.cwd ? [{ label: "Folder", value: <span className="font-mono">{request.cwd}</span> }] : []),
              ...(verdict.action_hash
                ? [{ label: "Hash to sign", value: <span className="font-mono">{middleTruncate(verdict.action_hash, 8, 6)}</span> }]
                : []),
              ...(signature ? [{ label: "Signed", value: <span className="font-mono">{middleTruncate(signature)}</span> }] : []),
              ...(verdict.proposal_id
                ? [{ label: "Proposal", value: <span className="font-mono">{verdict.proposal_id}</span> }]
                : []),
            ]}
          />
        </PaneSection>
      ) : null}
    </article>
  );
}
