import { ClockCounterClockwise } from "@phosphor-icons/react";
import { EmptyState } from "@/components/EmptyState";

/** Not ported yet (TRANSFER_PLAN §6.1): an empty state until its wave. */
export function AuditUndo() {
  return <EmptyState icon={ClockCounterClockwise} title="Audit: not ported yet" hint="Wave 3: the audit chain and undo land here." className="h-full" />;
}
