"""Knowledge upload and search (T1). Scanning is the Solar Shield (T2), called from ingest."""

from fastapi import APIRouter, File, Form, Request, Response, UploadFile

from app import audit
from app.errors import ApiError
from app.knowledge import TooLarge, UnsupportedFile, ingest, search
from app.schemas import Doc, DocListResponse, DocUploadResponse, KnowledgeHit, KnowledgeSearchResponse
from app.shield import Shield
from app.ws import hub

router = APIRouter(prefix="/api", tags=["knowledge"])

_HIT_FIELDS = set(KnowledgeHit.model_fields)


@router.post("/docs", status_code=201)
async def upload_doc(request: Request, response: Response, file: UploadFile = File(...),
                     trust: str = Form("untrusted")) -> DocUploadResponse:
    if trust not in ("trusted", "untrusted"):
        raise ApiError(422, "VALIDATION", "trust must be 'trusted' or 'untrusted'", {"trust": trust})
    conn = request.app.state.db
    data = await file.read()
    try:
        result = ingest(conn, Shield(conn), file.filename or "upload", data, trust,  # type: ignore[arg-type]
                        mime=file.content_type)
    except TooLarge as e:
        raise ApiError(413, "TOO_LARGE", str(e)) from None
    except UnsupportedFile as e:
        raise ApiError(415, "UNSUPPORTED", str(e)) from None
    if result.created:
        audit.append(conn, "user", "doc.quarantined" if result.doc.status == "quarantined" else "doc.uploaded",
                     result.doc.id, {"filename": result.doc.filename, "sha256": result.doc.sha256,
                                     "trust": result.doc.trust, "findings": len(result.findings)})
        for finding in result.findings:
            await hub.emit("scan.finding", finding.model_dump())
    if result.warnings:
        response.headers["X-Helios-Warning"] = "; ".join(result.warnings)
    return DocUploadResponse(doc=result.doc, findings=result.findings)


@router.get("/docs")
async def list_docs(request: Request) -> DocListResponse:
    rows = request.app.state.db.execute(
        "SELECT id, filename, mime, sha256, trust, status, size_bytes, created_at"
        " FROM docs ORDER BY created_at DESC, id DESC").fetchall()
    return DocListResponse(docs=[Doc(**dict(r)) for r in rows])


@router.get("/knowledge/search")
async def knowledge_search(request: Request, q: str, k: int = 5) -> KnowledgeSearchResponse:
    hits = search(request.app.state.db, q, max(1, min(k, 10)))
    return KnowledgeSearchResponse(hits=[KnowledgeHit(**h.model_dump(include=_HIT_FIELDS)) for h in hits])
