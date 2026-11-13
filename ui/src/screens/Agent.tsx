import { Robot } from "@phosphor-icons/react";
import { EmptyState } from "@/components/EmptyState";

/** Not ported yet (TRANSFER_PLAN §6.1): an empty state until its wave. */
export function Agent() {
  return <EmptyState icon={Robot} title="Agent: not ported yet" hint="Wave 2: the agent run and the freeze signing land here." className="h-full" />;
}
