"""Generate fixtures/uploads/customer_data_policy.pdf from fixtures/src/policy.md (spec 2.3).

Standard library only: writes a minimal one-page PDF 1.4 with real text objects, so pypdf
(the knowledge ingester) extracts the policy text exactly. Deterministic output.
Run: python seed/gen_policy_pdf.py
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "fixtures" / "src" / "policy.md"
OUT = ROOT / "fixtures" / "uploads" / "customer_data_policy.pdf"


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build(lines: list[str]) -> bytes:
    title, body = lines[0], lines[1:]
    ops = ["BT", "/F2 16 Tf", "72 760 Td", f"({_esc(title)}) Tj", "/F1 11 Tf", "0 -30 Td"]
    for line in body:
        ops += [f"({_esc(line)}) Tj", "0 -18 Td"]
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
        b"<< /Title (Customer Data Handling Policy v1.2) /Producer (HeliOS seed) >>",
    ]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += (b"trailer\n<< /Size %d /Root 1 0 R /Info 7 0 R >>\nstartxref\n%d\n%%%%EOF\n"
            % (len(objects) + 1, xref))
    return bytes(out)


def main() -> None:
    lines = [ln.rstrip() for ln in SRC.read_text(encoding="utf-8").splitlines() if ln.strip()]
    OUT.write_bytes(build(lines))
    print(f"[gen_policy_pdf] wrote {OUT.relative_to(ROOT)} ({len(lines) - 1} policy lines)")


if __name__ == "__main__":
    main()
