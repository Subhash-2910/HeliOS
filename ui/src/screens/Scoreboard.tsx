import { GridFour } from "@phosphor-icons/react";
import { EmptyState } from "@/components/EmptyState";

/** Not ported yet (TRANSFER_PLAN §6.1): an empty state until its wave. */
export function Scoreboard() {
  return <EmptyState icon={GridFour} title="Scoreboard: not ported yet" hint="Wave 3: the attack-suite scoreboard lands here." className="h-full" />;
}
