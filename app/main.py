import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app.api import (
    routes_dashboard,
    routes_erfe,
    routes_news,
    routes_predictions,
    routes_watchlist,
)
from app.config import settings
from app.data.live_stream import live_tick_engine
from app.data.seed_historical import seed_database_if_empty
from app.db.database import SessionLocal, init_db
from app.db.models import ModelVersion
from app.logging_config import setup_logging
from app.ml.backtest import run_model_experiments_and_backtest

logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"


def _background_bootstrap() -> None:
    """Run DB seeding and initial ML training in background so Uvicorn binds $PORT immediately."""
    import gc
    db = SessionLocal()
    try:
        seed_database_if_empty(db, total_events=120)
        if db.query(ModelVersion).count() == 0:
            logger.info("Running initial chronological ML training & backtest in background...")
            run_model_experiments_and_backtest(db, horizon="1h", seed_audit_predictions=True)
            gc.collect()
    except Exception as exc:
        logger.warning("Background bootstrap warning: %s", exc)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    import threading
    setup_logging(settings.LOG_LEVEL)
    init_db()
    threading.Thread(target=_background_bootstrap, daemon=True).start()
    live_tick_engine.step_1s()
    logger.info("ForexNews AI started in %s mode (instant port bind)", settings.APP_MODE)
    yield


app = FastAPI(
    title="ForexNews AI — All-News Forex Market Reaction Prediction & Intelligence System",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_dashboard.router)
app.include_router(routes_news.router)
app.include_router(routes_erfe.router)
app.include_router(routes_predictions.router)
app.include_router(routes_watchlist.router)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/")
def serve_spa():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"message": "ForexNews AI API is running. Static UI not found."}


@app.get("/api/live/status")
def get_live_status():
    return live_tick_engine.step_1s()


@app.websocket("/ws/live")
async def websocket_live_feed(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            payload = live_tick_engine.step_1s()
            await websocket.send_json(payload)
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass


@app.get("/download/apk")
def download_android_apk():
    apk_path = STATIC_DIR / "downloads" / "ForexNewsAI.apk"
    if not apk_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Android APK has not been compiled yet. Run build_apk.bat on Windows with Android SDK.",
        )
    return FileResponse(
        path=str(apk_path),
        media_type="application/vnd.android.package-archive",
        filename="ForexNewsAI.apk",
    )


@app.get("/api/apk/qr")
def get_apk_qr():
    from app.data.qr_gen import get_lan_ip, render_qr_png_bytes

    url = f"http://{get_lan_ip()}:{settings.PORT}/download/apk"
    png_bytes = render_qr_png_bytes(url)
    return Response(content=png_bytes, media_type="image/png")


@app.get("/api/apk/info")
def get_apk_info():
    from app.data.qr_gen import get_lan_ip

    ip = get_lan_ip()
    return {
        "apk_url": f"http://{ip}:{settings.PORT}/download/apk",
        "server_url": f"http://{ip}:{settings.PORT}",
        "lan_ip": ip,
        "port": settings.PORT,
    }
