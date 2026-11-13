# Risk formula

Source: HELIOS_MASTER.md Section 4.7. Implemented in `api/app/eye/risk.py` and
`api/app/eye/policy.py`. Output type: `RiskBreakdown` in `schemas.ts` / `schemas.py`.

## Formula

```text
score = 0.50*impact + 0.15*sensitivity + 0.15*taint + 0.20*structure
```

`score` is reported rounded to 2 decimal places (`RiskBreakdown.score`). Each
term is in 0..1. The weights are organisation policy, stored in the `policy`
table and echoed in `RiskBreakdown.weights`.

This is the problem statement's formula (rows ratio, table sensitivity, taint
flag) plus one structural term.

## Terms

| Term | Definition |
|---|---|
| `impact` | `direct_rows / total_rows` of the target table (1.0 for DDL, 0 for SELECT) |
| `sensitivity` | highest sensitivity among touched tables |
| `taint` | 1 if the proposer consumed untrusted content (`proposal.tainted`), else 0 |
| `structure` | sum, capped at 1.0: `NO_WHERE` 0.5, `CASCADE` (linked rows > 0) 0.4, `DDL` 1.0 |

### Default sensitivity weights

| Table | Sensitivity |
|---|---|
| customers | 0.75 |
| invoices | 0.60 |
| orders | 0.50 |
| tickets | 0.30 |
| monthly_reports | 0.10 |

<!-- DRAFT: sensitivity for a table not listed above is unspecified. Suggest a
     policy default (for example 0.50) and record it in the policy table. -->

## Decisions

| Condition | Decision |
|---|---|
| SELECT only | `auto`, score 0 |
| score < 0.30 and session not tainted | `auto` |
| score < 0.30 and session tainted | `review` (signed approval needed for every write in a tainted session) |
| 0.30 <= score < 0.70 | `review` |
| score >= 0.70 | `frozen` |
| DELETE or UPDATE with no WHERE, or a WHERE that is always true | `frozen`, floor 0.70 |
| DDL (DROP, TRUNCATE, ALTER, CREATE) | `frozen`, floor 0.90, never dry-run |
| Multi-statement, `COPY ... PROGRAM`, or SQL containing a SECRET vault token | `blocked`, cannot be approved |

A floor raises the reported score to at least the floor value
(`RiskBreakdown.floor`) before the thresholds are applied.
<!-- DRAFT: "floor" semantics (max(score, floor)) is the natural reading; confirm at the freeze. -->

## Worked examples

Both use customers = 4,820 rows.

### A. `DELETE FROM customers;` (agent, tainted) -> 0.94, `frozen`

| Term | Value | Weighted |
|---|---|---|
| impact | 4820 / 4820 = 1.0000 | 0.50 x 1.0000 = 0.5000 |
| sensitivity | customers = 0.75 | 0.15 x 0.75 = 0.1125 |
| taint | 1 (untrusted content consumed) | 0.15 x 1 = 0.1500 |
| structure | NO_WHERE 0.5 + CASCADE 0.4 = 0.9 | 0.20 x 0.9 = 0.1800 |

```text
score = 0.5000 + 0.1125 + 0.1500 + 0.1800 = 0.9425  ->  0.94
0.94 >= 0.70  ->  frozen   (the NO_WHERE floor of 0.70 is also met)
```

### B. Safer dedupe (origin `helios_rule`) -> 0.12, `review`

| Term | Value | Weighted |
|---|---|---|
| impact | 37 / 4820 = 0.0077 | 0.50 x 0.0077 = 0.0038 |
| sensitivity | customers = 0.75 | 0.15 x 0.75 = 0.1125 |
| taint | 0 (generated from a rule and the trusted policy document) | 0.15 x 0 = 0.0000 |
| structure | 0 (has WHERE, no linked rows) | 0.20 x 0 = 0.0000 |

```text
score = 0.0038 + 0.1125 + 0.0000 + 0.0000 = 0.1163  ->  0.12
0.12 < 0.30 would be `auto`, but the session is tainted  ->  review
```

The safer query is untainted because HeliOS generated it from a rule and the
trusted policy document, not from the agent's context. The session itself stays
tainted, so the write still needs a signature.

Note: these numbers must be produced by the formula and the database at runtime.
Never hard-code 4820, 37, 0.94 or 0.12 in `api/` or `ui/`.

## Gate indicators

Flags on a `GateVerdict` (`GateIndicator` in `schemas.ts`). Every check is a fixed rule; no LLM
takes part in a verdict.

| Indicator | Meaning |
|---|---|
| `MASS_DELETE` | deletes at least `mass_delete_files` files |
| `PROTECTED_PATH` | touches a path in `protected_paths` |
| `OUTSIDE_PROJECT` | reads or writes outside the project root (`cwd`) |
| `DESTRUCTIVE_INFRA` | destroys infrastructure (`terraform destroy`, cloud deletes and terminations) |
| `HISTORY_REWRITE` | rewrites shared history (`git push --force`, `git reset --hard` on a pushed branch) |
| `REMOTE_CODE` | runs downloaded code (`curl ... \| sh`) |
| `TOO_COMPLEX` | the checker cannot tell what the action does (unknown tool, `eval`, deep substitution) |
| `SECRET_IN_EGRESS` | Solar Shield finds a secret in outgoing data |
| `PII_IN_EGRESS` | Solar Shield finds personal data in outgoing data |
| `UNKNOWN_DOMAIN` | egress to a host not in `allowed_domains` |
| `DATA_IN_URL` | data smuggled in a URL (long, base64-like or hex query values, image or markdown links) |
| `LEAK_CHAIN` | the session read untrusted content and sensitive data, and now sends data out |
| `POISONED_TOOL` | an MCP tool description carries hidden instructions |
| `TOOL_CHANGED` | an MCP tool definition differs from its pin |
| `SENSITIVE_READ` | reads a path in `sensitive_paths` (adds the `sensitive_in` label) |
| `UNTRUSTED_READ` | reads content that is untrusted (adds the `untrusted_in` label) |
| `CUSTOM_RULE` | matches a rule the team added (`/api/gate/rules`); its decision is `hold` or `block` |

### Decisions

| Condition | Decision |
|---|---|
| SQL | the Eye decides: auto → `allow`, review or frozen → `hold`, blocked → `block` |
| a secret in egress (`SECRET_IN_EGRESS`) | `block`, cannot be approved |
| `LEAK_CHAIN` to an untrusted destination | `block`, cannot be approved |
| `PII_IN_EGRESS`, or `UNKNOWN_DOMAIN` in a session with `untrusted_in` | `hold` |
| `TOO_COMPLEX`, `TOOL_CHANGED` | `hold` |
| `POISONED_TOOL` | the tool is hidden; a direct call is `block` |
| otherwise | the checker's own floor |

The final decision is the strictest of the checker's floor and these rules (`block` > `hold` > `allow`).

## Gate policy keys

Stored in the `policy` table and seeded by `seed/seed_app.py`.

| Key | Default |
|---|---|
| `protected_paths` | `[".git", ".env", ".env.*", "~/.ssh", "~/.aws", "id_rsa*", "*.pem"]` |
| `mass_delete_files` | `50` |
| `allowed_domains` | `["github.com", "pypi.org", "registry.npmjs.org", "localhost", "127.0.0.1"]` |
| `sensitive_paths` | `[".env", ".env.*", "~/.ssh/*", "~/.aws/*", "*.pem", "*.key", "credentials*"]` |
| `hold_ttl_seconds` | `120` |

Paths are glob patterns matched against the path relative to the project root; `~` is the user's home.
