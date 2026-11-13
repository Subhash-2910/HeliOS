import { ClockCounterClockwise } from "@phosphor-icons/react";
import { EmptyState } from "@/components/EmptyState";

/** Empty state until this screen is built. */
export function AuditUndo() {
  return <EmptyState icon={ClockCounterClockwise} title="Audit" hint="The audit chain and undo appear here." className="h-full" />;
}
