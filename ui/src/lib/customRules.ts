/**
 * Your rules and the editable gate settings (contracts/api.md, "Gate":
 * /api/gate/rules and /api/gate/policy). Custom rules are fixed glob
 * patterns; they can only hold or block, so they only make HeliOS stricter.
 */
import type {
  CustomRule,
  CustomRuleDecision,
  CustomRuleFileFormat,
  CustomRuleImportRequest,
  CustomRuleImportResponse,
  CustomRuleListResponse,
  CustomRulePatch,
  CustomRuleSpec,
  CustomRuleTarget,
  GatePolicy,
  GatePolicyPatch,
} from "@contracts/schemas";
import { type CallOptions, request } from "@/lib/api";

const rulePath = (id: string) => `/api/gate/rules/${encodeURIComponent(id)}`;

export const customRulesApi = {
  list: (o?: CallOptions) => request<CustomRuleListResponse>("GET", "/api/gate/rules", o),
  create: (body: CustomRuleSpec, o?: CallOptions) => request<CustomRule>("POST", "/api/gate/rules", { ...o, body }),
  patch: (id: string, body: CustomRulePatch, o?: CallOptions) =>
    request<CustomRule>("PATCH", rulePath(id), { ...o, body }),
  remove: (id: string, o?: CallOptions) => request<null>("DELETE", rulePath(id), o),
  importFile: (body: CustomRuleImportRequest, o?: CallOptions) =>
    request<CustomRuleImportResponse>("POST", "/api/gate/rules/import", { ...o, body }),
  getPolicy: (o?: CallOptions) => request<GatePolicy>("GET", "/api/gate/policy", o),
  patchPolicy: (body: GatePolicyPatch, o?: CallOptions) =>
    request<GatePolicy>("PATCH", "/api/gate/policy", { ...o, body }),
} as const;

export const RULE_TARGETS: readonly CustomRuleTarget[] = ["command", "path", "domain", "tool"];

export const TARGET_INFO: Record<CustomRuleTarget, { label: string; hint: string; example: string }> = {
  command: {
    label: "Shell command",
    hint: "Matches the whole command and each command in a pipeline.",
    example: "kubectl delete *",
  },
  path: {
    label: "File path",
    hint: "Matches a file tool's path, relative to the project root.",
    example: "infra/prod/**",
  },
  domain: {
    label: "Domain",
    hint: "Matches the host an agent sends a request to.",
    example: "*.internal.example",
  },
  tool: {
    label: "Tool name",
    hint: "Matches the tool's name, e.g. Bash or an MCP tool.",
    example: "mcp__github__*",
  },
};

export const RULE_DECISIONS: readonly CustomRuleDecision[] = ["hold", "block"];

export const CUSTOM_DECISION_WORD: Record<CustomRuleDecision, string> = { hold: "Needs you", block: "Blocked" };

/** "json" for .json, "yaml" for .yaml/.yml, null for anything else. */
export function fileFormat(filename: string): CustomRuleFileFormat | null {
  const lower = filename.toLowerCase();
  if (lower.endsWith(".json")) return "json";
  if (lower.endsWith(".yaml") || lower.endsWith(".yml")) return "yaml";
  return null;
}

/** One entry of a 422 import answer: `details.errors`. */
export interface ImportError {
  index: number;
  field: string;
  message: string;
}

export function importErrors(details: Record<string, unknown>): ImportError[] {
  const errors = details.errors;
  if (!Array.isArray(errors)) return [];
  return errors.flatMap((item: unknown) => {
    if (typeof item !== "object" || item === null) return [];
    const entry = item as Record<string, unknown>;
    const index = typeof entry.index === "number" ? entry.index : -1;
    const field = typeof entry.field === "string" ? entry.field : "";
    const message = typeof entry.message === "string" ? entry.message : "";
    return [{ index, field, message }];
  });
}

/** The example rules file the "Download example file" link saves. Built in the browser. */
export const EXAMPLE_RULES_YAML = `# HeliOS rules file. Each rule is a fixed glob pattern.
# decision: hold (waits for your signature) or block (never runs).
rules:
  - name: No cluster deletes from agents
    target: command
    pattern: "kubectl delete *"
    decision: hold
    reason: Deleting cluster resources needs a person.
  - name: Production infra is off limits
    target: path
    pattern: "infra/prod/**"
    decision: block
    reason: Agents never change production infrastructure.
  - name: Pull requests need a person
    target: tool
    pattern: mcp__github__create_pull_request
    decision: hold
    reason: A person opens pull requests.
`;

export function downloadExampleRules(): void {
  const blob = new Blob([EXAMPLE_RULES_YAML], { type: "application/yaml" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "helios-rules.example.yaml";
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

// ---------------------------------------------------------------- gate policy

export type PolicyListKey = "protected_paths" | "sensitive_paths" | "allowed_domains";
export type PolicyNumberKey = "mass_delete_files" | "hold_ttl_seconds";

export const POLICY_LIST_KEYS: readonly PolicyListKey[] = ["protected_paths", "sensitive_paths", "allowed_domains"];
export const POLICY_NUMBER_KEYS: readonly PolicyNumberKey[] = ["mass_delete_files", "hold_ttl_seconds"];

/** The settings form: lists as lists, numbers as the text being typed. */
export type PolicyDraft = Record<PolicyListKey, string[]> & Record<PolicyNumberKey, string>;

export function policyDraft(policy: GatePolicy): PolicyDraft {
  return {
    protected_paths: [...policy.protected_paths],
    sensitive_paths: [...policy.sensitive_paths],
    allowed_domains: [...policy.allowed_domains],
    mass_delete_files: String(policy.mass_delete_files),
    hold_ttl_seconds: String(policy.hold_ttl_seconds),
  };
}

function sameList(a: readonly string[], b: readonly string[]): boolean {
  return a.length === b.length && a.every((item, index) => item === b[index]);
}

/**
 * Only the keys that changed. Numbers that do not parse are sent as typed
 * (NaN is not sent: the key is reported in `invalid` instead).
 */
export function policyPatch(
  policy: GatePolicy,
  draft: PolicyDraft,
): { patch: GatePolicyPatch; invalid: PolicyNumberKey[] } {
  const patch: GatePolicyPatch = {};
  const invalid: PolicyNumberKey[] = [];
  for (const key of POLICY_LIST_KEYS) {
    if (!sameList(policy[key], draft[key])) patch[key] = draft[key];
  }
  for (const key of POLICY_NUMBER_KEYS) {
    const text = draft[key].trim();
    const value = Number(text);
    if (text.length === 0 || !Number.isInteger(value)) {
      invalid.push(key);
      continue;
    }
    if (value !== policy[key]) patch[key] = value;
  }
  return { patch, invalid };
}
