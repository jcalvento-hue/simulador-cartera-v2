"""
Simulador de Cartera v2 — Backend FastAPI
Punto de entrada principal
"""
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import os

from models import init_db, SessionLocal, HistorialPrecios
from market import random_walk_loop, generar_historial_inicial
from routers import auth, docente, grupos
from routers import informes


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Inicializar DB y datos seed
    init_db()
    # Generar historial inicial si la DB no tiene puntos
    # (ocurre en cada nuevo deploy en Render, que tiene disco efímero)
    db = SessionLocal()
    try:
        tiene_historial = db.query(HistorialPrecios).first() is not None
    finally:
        db.close()
    if not tiene_historial:
        print("[startup] DB sin historial — generando historial GBM inicial...", flush=True)
        generar_historial_inicial()
        print("[startup] Historial inicial generado.", flush=True)
    # Lanzar el loop del mercado en background
    task = asyncio.create_task(random_walk_loop())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title="Simulador de Cartera — FCE UNICEN",
    version="2.0.0",
    lifespan=lifespan
)

# CORS — permite el frontend desde cualquier origen (Moodle)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(auth.router)
app.include_router(docente.router)
app.include_router(grupos.router)
app.include_router(informes.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "version": "2.0.0"}


# Servir el frontend estático (si está en /static)
static_dir = os.path.join(os.path.dirname(__file__), "static")
quicknotes_dir = os.path.join(os.path.dirname(__file__), "routers", "quicknotes")
if os.path.isdir(static_dir):
    # Montar quicknotes desde routers/quicknotes/ antes del mount general
    if os.path.isdir(quicknotes_dir):
        app.mount("/static/quicknotes", StaticFiles(directory=quicknotes_dir), name="quicknotes")
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/", include_in_schema=False)
    @app.get("/{path:path}", include_in_schema=False)
    def serve_frontend(path: str = ""):
        index = os.path.join(static_dir, "index.html")
        if os.path.exists(index):
            return FileResponse(index)
        return {"detail": "Frontend no encontrado"}
