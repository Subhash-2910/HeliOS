/** One colour per proposal status, so every screen shows the same chip. */
import type { ProposalStatus } from "@contracts/schemas";
import type { TagTone } from "@/components/Tag";

export const PROPOSAL_STATUS_TONE: Partial<Record<ProposalStatus, TagTone>> = {
  frozen: "danger",
  blocked: "danger",
  failed: "danger",
  review: "ember",
  approved: "violet",
  executed: "ok",
};
