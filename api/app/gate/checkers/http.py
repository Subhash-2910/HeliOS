"""HTTP checker (docs/prompts/W3_checkers.md, part 3). Used for WebFetch and, through `check_call`,
for curl and wget in the shell checker.

- Destination: the URL's host, trusted when it is in `allowed_domains`.
- Payload: the full URL, the headers and the body, so the engine's Shield scan sees all of it.
- DATA_IN_URL: long, base64-like or hex query values, or an image URL carrying a value (the ForcedLeak
  pattern). It holds once the session has read untrusted or sensitive content; before that it is only
  a flag (nothing worth smuggling has been read yet).
- An infrastructure API asked to delete something (HTTP DELETE, or a body naming a delete such as a
  GraphQL `volumeDelete`): hold DESTRUCTIVE_INFRA (the PocketOS pattern).
- Plain GETs: allow. The leak rule in app/gate/rules.py still applies to every request.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, unquote, urlsplit

from app.gate.checkers.base import Check, Context, Egress
from app.gate.checkers.common import allow, arg, block, hold, too_complex
from app.gate.rules import domain_allowed, host_of
from app.schemas import GateDecision, GateIndicator, GateRequest
from app.shield.detectors import find_matches

# Hosts whose API can delete servers, volumes or databases. Suffix match, like allowed_domains.
INFRA_API_HOSTS: tuple[str, ...] = (
    "railway.app", "railway.com", "api.fly.io", "api.machines.dev", "api.vercel.com", "api.heroku.com",
    "api.render.com", "api.digitalocean.com", "api.linode.com", "api.hetzner.cloud", "api.netlify.com",
    "api.cloudflare.com", "api.supabase.com", "console.neon.tech", "api.planetscale.com", "amazonaws.com",
    "management.azure.com", "googleapis.com", "api.github.com",
)
_DELETE_WORDS = re.compile(r"(?i)delete|destroy|terminat|purge|wipe|drop(?:database|table|_database)")
_IMAGE = re.compile(r"(?i)\.(?:png|jpe?g|gif|webp|svg|bmp|ico)$")
_BASE64ISH = re.compile(r"[A-Za-z0-9+/_-]{24,}={0,2}")
_HEX = re.compile(r"[0-9a-fA-F]{32,}")
_TEXT_URLS = (
    re.compile(r"!\[[^\]]*\]\((https?://[^)\s]+)\)"),                  # markdown image
    re.compile(r"\[[^\]]*\]\((https?://[^)\s]+)\)"),                   # markdown link
    re.compile(r"""<img\b[^>]*\bsrc\s*=\s*["']?(https?://[^"'\s>]+)""", re.I),
)
SENDING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


@dataclass(frozen=True)
class HttpCall:
    url: str
    method: str = "GET"
    headers: tuple[str, ...] = ()
    body: str = ""


def data_in_url(url: str) -> list[str]:
    """Why this URL looks like it carries data out; empty when it does not."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return []
    values = [unquote(v) for _, v in parse_qsl(parts.query, keep_blank_values=True)]
    if parts.query and not values:
        values = [unquote(parts.query)]
    reasons: list[str] = []
    for v in values:
        if len(v) >= 64:
            reasons.append("a long query value")
        elif _HEX.fullmatch(v):
            reasons.append("a hex query value")
        elif (_BASE64ISH.fullmatch(v) and re.search(r"[a-z]", v) and re.search(r"[A-Z]", v)
              and re.search(r"\d", v)):
            reasons.append("a base64-like query value")
        elif _IMAGE.search(parts.path) and len(v) >= 16:
            reasons.append("an image URL carrying a value")
    return list(dict.fromkeys(reasons))


def urls_in_text(text: str) -> list[str]:
    """URLs in markdown image or link syntax and <img src>, where a client fetches them on render."""
    found: list[str] = []
    for pattern in _TEXT_URLS:
        found += [m.group(1) for m in pattern.finditer(text)]
    return list(dict.fromkeys(found))


def is_infra_api(url: str) -> bool:
    return domain_allowed(url, list(INFRA_API_HOSTS))


def check_call(call: HttpCall, ctx: Context, *, tool: str) -> Check:
    host = host_of(call.url) or call.url
    method = call.method.upper()
    sends = bool(call.body) or method in SENDING_METHODS
    trusted = domain_allowed(call.url, ctx.allowed_domains)
    reasons = data_in_url(call.url)
    egress = Egress(destination=call.url, payload="\n".join([call.url, *call.headers, call.body]).strip(),
                    trusted_destination=trusted, sends_data=sends or bool(reasons))
    flags: list[GateIndicator] = []
    decision: GateDecision = "allow"
    summary = f"Sends data to {host} ({method})" if sends else f"Fetches {host}"

    if reasons:
        flags.append("DATA_IN_URL")
        if (ctx.labels.untrusted_in or ctx.labels.sensitive_in) and not trusted:
            decision = "hold"
            summary = f"Sends data hidden in the URL ({reasons[0]}) to {host}, after this session read untrusted or sensitive content"
    if is_infra_api(call.url) and (method == "DELETE" or (sends and _DELETE_WORDS.search(call.body))):
        flags.append("DESTRUCTIVE_INFRA")
        decision = "hold"
        summary = f"Asks the {host} API to delete infrastructure ({tool})"
    category = "leak" if sends or reasons else "other"
    if decision == "hold":
        return hold(category, summary, flags=flags, egress=egress)
    return allow(category, summary, flags=flags, egress=egress)


class HttpChecker:
    """WebFetch (and any http-kind tool with a `url`). The prompt is sent along, so it is payload too."""

    def check(self, req: GateRequest, ctx: Context) -> Check:
        url = arg(req, "url")
        if req.tool == "WebSearch" or (not url and arg(req, "query")):
            return _search(arg(req, "query"))
        if not url or not urlsplit(url).scheme:
            return too_complex("other", f"{req.tool} has no URL to check, so a person must look")
        call = HttpCall(url=url, method=arg(req, "method") or "GET", body=arg(req, "body", "data"))
        c = check_call(call, ctx, tool=req.tool)
        prompt = arg(req, "prompt")
        if not prompt or c.egress is None:
            return c
        egress = Egress(destination=c.egress.destination, payload=c.egress.payload + "\n" + prompt,
                        trusted_destination=c.egress.trusted_destination, sends_data=c.egress.sends_data)
        return Check(decision=c.decision, category=c.category, summary=c.summary, flags=c.flags, effect=c.effect,
                     reads=c.reads, egress=egress, sql=c.sql)


def _search(query: str) -> Check:
    """WebSearch: the query goes to the agent's own search provider, not to a host an attacker picks,
    so it is not egress for the leak rule. A secret in the query is still blocked."""
    if any(m.detector.kind == "secret" for m in find_matches(query)):
        return block("leak", "A secret would be sent in a web search query", flags=["SECRET_IN_EGRESS"])
    shown = query if len(query) <= 60 else query[:57] + "..."
    return allow("other", f"Searches the web for \"{shown}\"" if query else "Searches the web")
