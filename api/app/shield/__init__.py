"""Solar Shield: local secret and PII detection, tokenisation and rehydration (spec 5.2).

Public API:
    Shield(conn).scan_upload(units, doc_id)        -> UploadScan
    Shield(conn).redact_outbound(payload, session) -> (redacted payload, findings)
    Shield(conn).rehydrate_pii(text, scope)        -> text  (raises SecretTokenError)
"""

from app.shield.scan import SecretTokenError, Shield, TextScan, UploadScan

__all__ = ["Shield", "TextScan", "UploadScan", "SecretTokenError"]
