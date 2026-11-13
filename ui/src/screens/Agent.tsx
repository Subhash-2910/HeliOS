import { Robot } from "@phosphor-icons/react";
import { EmptyState } from "@/components/EmptyState";

/** Empty state until this screen is built. */
export function Agent() {
  return <EmptyState icon={Robot} title="Agent" hint="The agent run and the freeze signing appear here." className="h-full" />;
}
