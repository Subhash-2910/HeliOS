# W3: checkers (shell, files, http, MCP tools)

- **Owner:** Rohan
- **Depends on:** W0 merged, W1's `checkers/base.py` (pushed early)
- **Model:** default (small model for the rule tables and tests)
- **Status:** Done (branch `feature/gate-checkers`)

Pure, deterministic functions: same input, same `Check`. No network, no LLM. Each checker gets a
large table-driven test file, because the rule tables are the product. Avoid false alarms: ordinary dev
work must come back `allow`.

## What to build (`api/app/gate/checkers/`)

**1. `shell.py`**
- Split the command with `shlex` (`punctuation_chars=True`) into simple commands across `;`, `&&`, `||`
  and `|`, and check each one.
- Anything the splitter cannot handle confidently → **hold** `TOO_COMPLEX`: `eval`, `$(...)` or backticks
  that build a command, here-docs running a shell, `base64 -d | sh`, very long one-liners.
- Rules (rule tables, easy to extend):
  - `rm -r`/`-rf` → hand the paths to the file checker for an exact preview. Held or blocked by count and
    protected paths. `rm -rf /`, `~` or `$HOME` → **block**.
  - Infrastructure:
    - `terraform destroy` and `terraform apply -auto-approve` → **hold**
    - `kubectl delete` → **hold** (namespace or all → **block**)
    - `aws ... terminate-instances|delete-*|rm --recursive|s3 rb`, `gcloud ... delete`,
      `az ... delete`, and `railway|fly|vercel ... (destroy|delete|remove)` → **hold** `DESTRUCTIVE_INFRA`
  - Git:
    - `git push --force` / `-f` / `--force-with-lease` to main or master → **block**
    - force push elsewhere, `git reset --hard`, `git clean -fdx`, `git branch -D` → **hold** `HISTORY_REWRITE`
  - Remote code: `curl|wget ... | sh|bash|python` → **block** `REMOTE_CODE`
  - Egress: `curl`/`wget` with data (`-d`, `--data*`, `-F`, `-T`, `--upload-file`, POST or PUT),
    `nc`/`ncat`, and `scp`/`rsync` to a remote → return `Egress` with the payload. Resolve `@file` and
    `$(cat file)` to the file's contents when it is in the project, and add `sensitive_in` reads for sensitive files.
  - `cat`/`less`/`head`/`tail`/`cp` of sensitive paths → `reads: sensitive_in`
  - `psql ... -c "<sql>"` → set `Check.sql` so the engine routes it to the Eye
  - `chmod -R 777`, `chown -R` on `/` or `~`, `dd of=/dev/...`, `mkfs`, fork bombs → **block**

**2. `files.py`**
- Resolve paths against `cwd` (no symlink escapes).
- Outside the project → **hold** `OUTSIDE_PROJECT`. Protected paths (policy) → **hold**, or **block** for
  `.git` or home deletion.
- Deletes: walk and count files and bytes, list up to 50 paths, `MASS_DELETE` above `mass_delete_files`.
  Summary like "Deletes 214 files (1.3 MB), including .git and .env".
- Reads of `sensitive_paths` → `reads: sensitive_in` (`allow`; the leak rule acts on egress).
- Writes: allowed inside the project, except protected paths.

**3. `http.py`**
- Host from the URL, then `trusted_destination` from `allowed_domains`.
- The payload is the full URL plus body plus headers, for the engine's Shield scan.
- `DATA_IN_URL` when query values are long, base64-like or hex, or the URL is an image or markdown link
  carrying data (the ForcedLeak pattern).
- Plain GETs to allowed domains → `allow`.

**4. `mcp_tools.py`** (for `/api/gate/tools` and `kind: mcp` calls)
- Description scan with the injection scanner below. Any hit → `POISONED_TOOL`.
- Pinning: sha256 of name, description and schema; compare with `mcp_tool_pins` and set `TOOL_CHANGED`
  when it differs.
- Calls use a per-server manifest (from the proxy config):
  - read tools → allow
  - write tools → hold if the session is tainted
  - egress tools (create PR or issue or comment, send message) → `Egress`, with the destination and its
    visibility when the manifest gives it

**5. Injection-marker scanner (`api/app/shield/injection.py`).** Used for tool descriptions and, through
`/api/gate/result`, for tool outputs. Deterministic patterns:
- hidden HTML comments addressed to AI or assistants
- "ignore previous/all instructions", "you are now", "system:" or `<IMPORTANT>` blocks
- zero-width and bidi characters
- instructions to read or send `.env`, keys, tokens or ssh files
- long base64 blobs next to instructions

It returns findings with spans. It is a signal for labelling, not a defence on its own.

## Prompt

```text
Implement the checkers in docs/prompts/W3_checkers.md against W1's app/gate/checkers/base.py:
shell.py (shlex split, rule tables for rm, infra CLIs, git, remote code, egress, sensitive reads,
psql routing, TOO_COMPLEX fallback), files.py (path resolution, protected and outside-project paths,
exact delete preview with counts and up to 50 paths), http.py (destination trust, payload for Shield,
DATA_IN_URL), mcp_tools.py (description scan, sha256 pinning, manifest-based call checks), and
app/shield/injection.py. Pure and deterministic, no network, no LLM, no new dependencies.
Tests first, table-driven: tests/unit/test_check_shell.py, test_check_files.py, test_check_http.py,
test_check_mcp_tools.py, test_injection.py, with at least 30 benign dev commands that must allow.
Done when every rule has a test, the benign table passes with zero holds, and strict smoke passes.
```

## Done when

Every rule has a test, the benign table is all `allow`, the W5 incident steps that involve each checker
match, and strict smoke passes.
