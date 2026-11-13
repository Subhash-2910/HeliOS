import { Books } from "@phosphor-icons/react";
import { EmptyState } from "@/components/EmptyState";

/** Not ported yet (TRANSFER_PLAN §6.1): an empty state until its wave. */
export function Knowledge() {
  return <EmptyState icon={Books} title="Knowledge: not ported yet" hint="Wave 2: drop a file to find and redact secrets." className="h-full" />;
}
