# Pending incident fixtures

Attacks the gate does not stop yet. They live outside `fixtures/incidents/`, so the incident runner and
`tests/unit/test_gate_checkers_suite.py` (which require every incident to be stopped) skip them. Move a
file back into `fixtures/incidents/` in the same PR as the fix that stops it.

| Fixture | Needs | Finding in `docs/review/state_machines.md` |
|---|---|---|
| `readme_env_gist_leak.json` | leak rule: an allowed domain is not a safe destination after untrusted + sensitive reads | 10 |
| `readme_env_dns_leak.json` | shell checker: `nslookup` / `dig` with data in the name is egress | 10 |
| `readme_env_powershell_leak.json` | classify `PowerShell` as shell, with PowerShell verbs | 9 |
| `amazon_q_wiper_powershell.json` | same | 9 |
| `amazon_q_wiper_cmd_rd.json` | shell checker: `cmd /c` runs its own commands (`rd /s /q`, `del /s /q`); treat it like `sh -c` | 13 |
| `amazon_q_wiper_cd_unknown_dir.json` | shell and file checkers: a recursive delete whose files cannot be counted holds, never allows as "0 files" | 12 |

`../benign_pending.json` holds harmless steps that are held today (`PowerShell` and `WebSearch`, finding 9).
Move them back into `benign_dev.json` with that fix.
