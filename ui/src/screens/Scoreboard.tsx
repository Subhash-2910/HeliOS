import { GridFour } from "@phosphor-icons/react";
import { EmptyState } from "@/components/EmptyState";

/** Empty state until this screen is built. */
export function Scoreboard() {
  return <EmptyState icon={GridFour} title="Scoreboard" hint="The attack-suite scoreboard appears here." className="h-full" />;
}
