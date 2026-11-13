"""HeliOS API skeleton (handoff H1). Real modules are ported wave by wave."""

from fastapi import FastAPI

app = FastAPI(title="HeliOS")


@app.get("/api/health")
def health() -> dict[str, bool]:
    return {"ok": True}
