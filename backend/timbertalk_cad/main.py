"""Startet FastAPI und liefert API und Frontend aus.

Start (im Ordner backend/): uvicorn timbertalk_cad.main:app --reload
"""

import mimetypes
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.staticfiles import StaticFiles

from timbertalk_cad.db import check_connection
from timbertalk_cad.features.assistant.api import router as assistant_router
from timbertalk_cad.features.designs.api import router as designs_router
from timbertalk_cad.features.templates.api import router as templates_router
from timbertalk_cad.features.templates.service import load_seeds_at_startup
from timbertalk_cad.features.usage import sending
from timbertalk_cad.features.usage.api import router as usage_router

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"

# Python 3.12 kennt .glb nur über /etc/mime.types (fehlt z. B. unter Windows).
mimetypes.add_type("model/gltf-binary", ".glb")

# Alle Endpunkte von Modul B liegen in diesem Router,
# damit Team A ihn später in seine App einbinden kann.
router = APIRouter(prefix="/api/cad")


@router.get("/health")
def health() -> dict:
    db_status = "verbunden" if check_connection() else "nicht gefunden"
    return {"status": "ok", "db": db_status}


router.include_router(templates_router)
router.include_router(designs_router)
router.include_router(assistant_router)
router.include_router(usage_router)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Beim Start: Migrationen von Team B und Entscheidungsbäume aus seeds/ laden.
    # Eine fehlerhafte YAML bricht den Start ab. Team A ruft load_seeds_at_startup()
    # und sending.start_at_startup() in seinem eigenen Start auf, wenn es den Router einbindet.
    load_seeds_at_startup()
    sending.start_at_startup()
    yield
    sending.stop()


app = FastAPI(title="TimberTalk CAD", lifespan=lifespan)
app.include_router(router)
# Zuletzt einbinden: "/" fängt sonst alle Pfade ab.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
