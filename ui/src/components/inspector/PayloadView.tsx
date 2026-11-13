import { payloadJson, type PayloadBlock, type PayloadBlockKind, readPayload } from "@/components/inspector/model";
import { TokenText } from "@/components/knowledge/RedactedText";
import { cn } from "@/lib/utils";

const BLOCK_LABEL: Record<PayloadBlockKind, string | null> = {
  text: null,
  tool_call: "Tool call",
  tool_result: "Tool result",
  other: "Block",
};

function Block({ block }: { block: PayloadBlock }) {
  const label = BLOCK_LABEL[block.kind];
  return (
    <div className="min-w-0">
      {label ? (
        <p className="m-0 mb-0.5 font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim">
          {label}
          {block.label ? <span className="ml-2 font-mono normal-case tracking-normal text-sun-gold">{block.label}</span> : null}
        </p>
      ) : null}
      <pre
        className={cn(
          "m-0 whitespace-pre-wrap font-mono text-sm leading-6 text-text [overflow-wrap:anywhere]",
          block.kind !== "text" && "rounded-chip border border-line bg-bg-0 px-3 py-2",
        )}
      >
        <TokenText text={block.text} />
      </pre>
    </div>
  );
}

export interface PayloadViewProps {
  /** `payload_redacted` from GET /api/llm-calls: already redacted by Solar Shield. */
  payload: unknown;
  className?: string;
}

/**
 * The exact payload that left the machine, message by message, with Solar
 * Shield tokens in cyan. A payload that is not a message list shows as JSON.
 */
export function PayloadView({ payload, className }: PayloadViewProps) {
  const messages = readPayload(payload);

  if (messages === null) {
    return (
      <pre
        className={cn(
          "m-0 whitespace-pre-wrap rounded-card border border-line bg-bg-0 px-4 py-3 font-mono text-sm leading-6 text-text [overflow-wrap:anywhere]",
          className,
        )}
      >
        <TokenText text={payloadJson(payload)} />
      </pre>
    );
  }

  return (
    <ol className={cn("m-0 flex list-none flex-col gap-2 p-0", className)} aria-label="Messages sent to the model">
      {messages.map((message, index) => (
        <li key={index} className="grid grid-cols-[84px_minmax(0,1fr)] gap-3 rounded-card border border-line bg-bg-2 px-3 py-2">
          <span className="pt-0.5 font-label text-sm font-semibold uppercase tracking-[0.1em] text-text-dim">
            {message.role}
          </span>
          <div className="flex min-w-0 flex-col gap-2">
            {message.blocks.length > 0 ? (
              message.blocks.map((block, blockIndex) => <Block key={blockIndex} block={block} />)
            ) : (
              <span className="text-sm text-text-dim">Empty message</span>
            )}
          </div>
        </li>
      ))}
    </ol>
  );
}
