import { Books } from "@phosphor-icons/react";
import { EmptyState } from "@/components/EmptyState";

/** Empty state until this screen is built. */
export function Knowledge() {
  return <EmptyState icon={Books} title="Knowledge" hint="Drop a file to find and redact secrets." className="h-full" />;
}
