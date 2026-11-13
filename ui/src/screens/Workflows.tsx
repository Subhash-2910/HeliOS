import { FlowArrow } from "@phosphor-icons/react";
import { EmptyState } from "@/components/EmptyState";

/** Not ported yet (TRANSFER_PLAN §6.1): an empty state until its wave. */
export function Workflows() {
  return <EmptyState icon={FlowArrow} title="Workflows: not ported yet" hint="Wave 3: the Sun Chariot replay lands here." className="h-full" />;
}
