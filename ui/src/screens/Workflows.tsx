import { FlowArrow } from "@phosphor-icons/react";
import { EmptyState } from "@/components/EmptyState";

/** Empty state until this screen is built. */
export function Workflows() {
  return <EmptyState icon={FlowArrow} title="Workflows" hint="The Sun Chariot replay appears here." className="h-full" />;
}
