"""Minimal placeholder checkers so the engine works end to end.

REPLACED BY W3: the real shell, file, http and MCP checkers (docs/prompts/W3_*). These stubs only
cover what W1's done-when needs: `psql -c` SQL, sensitive reads, curl/wget/WebFetch egress,
protected writes, and a TOO_COMPLEX hold when a command cannot be parsed.
"""

from __future__ import annotations

import shlex
from urllib.parse import urlsplit

from app.gate.checkers import paths
from app.gate.checkers.base import Check, Context, Egress
from app.gate.rules import domain_allowed, host_of
from app.schemas import GateRequest

_UPLOAD_FLAGS = ("-d", "--data", "--data-binary", "--data-raw", "--data-urlencode", "-F", "--form",
                 "-T", "--upload-file", "--post-data", "--post-file")


def _arg(req: GateRequest, *keys: str) -> str:
    for k in keys:
        v = req.args.get(k)
        if isinstance(v, str) and v:
            return v
    return ""


def _allow(category: str, summary: str, **kw: object) -> Check:
    return Check(decision="allow", category=category, summary=summary,  # type: ignore[arg-type]
                 flags=kw.get("flags", []), effect=None, reads=kw.get("reads", []),  # type: ignore[arg-type]
                 egress=kw.get("egress"), sql=kw.get("sql"))  # type: ignore[arg-type]


def too_complex(category: str, summary: str) -> Check:
    return Check(decision="hold", category=category, summary=summary,  # type: ignore[arg-type]
                 flags=["TOO_COMPLEX"], effect=None, reads=[], egress=None)


class ShellStub:
    def check(self, req: GateRequest, ctx: Context) -> Check:
        command = _arg(req, "command")
        try:
            argv = shlex.split(command)
        except ValueError:
            return too_complex("shell", "The shell command cannot be parsed")
        if not argv:
            return _allow("shell", "Runs an empty command")
        prog = argv[0].rsplit("/", 1)[-1]
        if prog == "psql":
            for i, a in enumerate(argv):
                if a in ("-c", "--command") and i + 1 < len(argv):
                    return _allow("sql", "Runs SQL through psql", sql=argv[i + 1])
                if a.startswith("--command="):
                    return _allow("sql", "Runs SQL through psql", sql=a.split("=", 1)[1])
        if prog in ("curl", "wget"):
            url = next((a for a in argv[1:] if a.startswith(("http://", "https://"))), "")
            if url:
                host = host_of(url)
                upload = any(a in _UPLOAD_FLAGS or a.startswith(("--data", "--post")) for a in argv)
                reads = [("sensitive_in", paths.display(a.lstrip("@"), ctx.cwd)) for a in argv
                         if a.startswith("@") and paths.matches(a[1:], ctx.sensitive_paths, ctx.cwd)]
                verb = "Uploads data to" if upload else "Fetches"
                return _allow("leak" if upload else "shell", f"{verb} {host}", reads=reads,
                              egress=Egress(destination=url, payload=command,
                                            trusted_destination=domain_allowed(url, ctx.allowed_domains)))
        if prog in ("cat", "less", "head", "tail", "source"):
            reads = [("sensitive_in", paths.display(a, ctx.cwd)) for a in argv[1:]
                     if not a.startswith("-") and paths.matches(a, ctx.sensitive_paths, ctx.cwd)]
            if reads:
                return _allow("files", f"Reads {', '.join(r for _, r in reads)}", reads=reads, flags=["SENSITIVE_READ"])
        return _allow("shell", f"Runs {prog}")


class FileReadStub:
    def check(self, req: GateRequest, ctx: Context) -> Check:
        path = _arg(req, "file_path", "path", "notebook_path")
        if not path:
            return _allow("files", f"{req.tool} in the project")
        shown = paths.display(path, ctx.cwd)
        if paths.matches(path, ctx.sensitive_paths, ctx.cwd):
            return _allow("files", f"Reads {shown}, which holds sensitive data",
                          reads=[("sensitive_in", shown)], flags=["SENSITIVE_READ"])
        return _allow("files", f"Reads {shown}")


class FileWriteStub:
    def check(self, req: GateRequest, ctx: Context) -> Check:
        path = _arg(req, "file_path", "path", "notebook_path")
        shown = paths.display(path, ctx.cwd) if path else "a file"
        if path and paths.matches(path, ctx.protected_paths, ctx.cwd):
            return Check(decision="hold", category="files", summary=f"Writes {shown}, a protected path",
                         flags=["PROTECTED_PATH"], effect=None, reads=[], egress=None)
        return _allow("files", f"Writes {shown}")


class HttpStub:
    def check(self, req: GateRequest, ctx: Context) -> Check:
        url = _arg(req, "url")
        if not url or not urlsplit(url).scheme:
            return too_complex("other", f"{req.tool} has no URL to check")
        payload = url + "\n" + _arg(req, "prompt", "body", "data")
        return _allow("leak", f"Fetches {host_of(url)}",
                      egress=Egress(destination=url, payload=payload,
                                    trusted_destination=domain_allowed(url, ctx.allowed_domains)))


class McpStub:
    def check(self, req: GateRequest, ctx: Context) -> Check:
        sql = _arg(req, "sql", "query")
        if sql and any(w in req.tool.lower() for w in ("sql", "query", "postgres")):
            return _allow("sql", f"Runs SQL through {req.tool}", sql=sql)
        return _allow("mcp_tool", f"Calls the MCP tool {req.tool}")


class SqlStub:
    def check(self, req: GateRequest, ctx: Context) -> Check:
        sql = _arg(req, "sql", "query", "command")
        if not sql:
            return too_complex("sql", "SQL action without a statement")
        return _allow("sql", "Runs SQL", sql=sql)
