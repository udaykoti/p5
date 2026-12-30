"""Pytest fixtures using an isolated in-memory SQLite database and temp storage dirs."""

from collections.abc import Generator
import os
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("MASTER_HOST", "127.0.0.1")
os.environ.setdefault("MASTER_PORT", "8000")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("BLENDER_PATH", "blender")
os.environ.setdefault("FFMPEG_PATH", "ffmpeg")
os.environ.setdefault("HEARTBEAT_INTERVAL", "5")
os.environ.setdefault("WORKER_TIMEOUT", "20")
os.environ.setdefault("MAX_RETRIES", "3")
os.environ.setdefault("SECRET_KEY", "test-suite-signing-secret-do-not-use-in-prod")
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("JWT_EXPIRE_MINUTES", "60")
os.environ.setdefault("CORS_ORIGINS", "http://localhost:8501,http://127.0.0.1:8501")
os.environ.setdefault("MAX_UPLOAD_MB", "10")
os.environ.setdefault("UPLOAD_DIR", "storage/test_uploads")
os.environ.setdefault("FRAMES_DIR", "storage/test_frames")
os.environ.setdefault("RENDER_TIMEOUT_SECONDS", "60")
os.environ.setdefault("RENDER_MEMORY_LIMIT_MB", "0")
os.environ.setdefault("LOG_LEVEL", "INFO")
os.environ.setdefault("LOG_FILE", "logs/test_app.log")
os.environ.setdefault("REDIS_TASK_QUEUE_KEY", "rendergrid:test:queue")
os.environ.setdefault("MASTER_BLENDER_VERSION", "4.2")
os.environ.setdefault("WORKER_API_KEY", "test-worker-shared-token-phase4")
os.environ.setdefault("SCHEDULER_MODE", "round_robin")
os.environ.setdefault("WORKER_MAX_CPU_PERCENT", "80.0")
os.environ.setdefault("WORKER_MIN_FREE_RAM_GB", "1.0")
os.environ.setdefault("METRICS_RETENTION_HOURS", "24")
os.environ.setdefault("METRICS_CLEANUP_INTERVAL_SECONDS", "3600")
os.environ.setdefault("RA_WEIGHT_BENCHMARK", "1.0")
os.environ.setdefault("RA_WEIGHT_FREE_CPU", "0.5")
os.environ.setdefault("RA_WEIGHT_FREE_RAM", "0.3")
os.environ.setdefault("RA_WEIGHT_GPU", "0.5")
os.environ.setdefault("RA_WEIGHT_QUEUE", "1.0")
os.environ.setdefault("ML_MODEL_PATH", "machine_learning/saved_models/nonexistent_test_model.joblib")
os.environ.setdefault("ML_MIN_PREDICTION_SECONDS", "0.05")
os.environ.setdefault("ML_DEFAULT_OVERHEAD_D_SECONDS", "0.5")
os.environ.setdefault("ML_MAPE_EPSILON", "0.1")
os.environ.setdefault("FFPROBE_PATH", "ffprobe")
os.environ.setdefault("VIDEOS_DIR", "storage/test_videos")
os.environ.setdefault("HEARTBEAT_CHECK_INTERVAL", "5")
os.environ.setdefault("TASK_TIMEOUT_MIN_SECONDS", "60")
os.environ.setdefault("TASK_TIMEOUT_MULTIPLIER", "3.0")
os.environ.setdefault("FFMPEG_TIMEOUT_SECONDS", "120")
os.environ.setdefault("VIDEO_CODEC", "libx264")
os.environ.setdefault("VIDEO_PIX_FMT", "yuv420p")


@pytest.fixture()
def test_upload_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    upload_root = tmp_path / "uploads"
    frames_root = tmp_path / "frames"
    videos_root = tmp_path / "videos"
    upload_root.mkdir(parents=True, exist_ok=True)
    frames_root.mkdir(parents=True, exist_ok=True)
    videos_root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("UPLOAD_DIR", str(upload_root))
    monkeypatch.setenv("FRAMES_DIR", str(frames_root))
    monkeypatch.setenv("VIDEOS_DIR", str(videos_root))

    from backend.config import get_settings

    get_settings.cache_clear()
    return upload_root


@pytest.fixture()
def test_engine(test_upload_dir: Path, tmp_path: Path):
    db_file = tmp_path / "test_rendergrid.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    from backend.models import Base

    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def db_session(test_engine) -> Generator[Session, None, None]:
    testing_session = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, class_=Session)
    session = testing_session()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(test_engine) -> Generator[TestClient, None, None]:
    from backend.database.session import get_db
    from backend.main import create_app

    app = create_app()
    testing_session = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, class_=Session)

    def _override_get_db() -> Generator[Session, None, None]:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
