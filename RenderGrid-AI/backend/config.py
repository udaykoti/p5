"""Application configuration loaded strictly from environment variables (.env).

No hardcoded fallback values are used for runtime configuration.
"""

from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

if ENV_FILE.exists():
    load_dotenv(dotenv_path=ENV_FILE, override=False)


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        raise RuntimeError(
            f"Missing required environment variable '{name}'. "
            f"Copy .env.example to .env and set {name}."
        )
    return value.strip()


def _require_int(name: str) -> int:
    raw = _require_env(name)
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(
            f"Environment variable '{name}' must be an integer, got '{raw}'."
        ) from exc


def _require_float(name: str) -> float:
    raw = _require_env(name)
    try:
        return float(raw)
    except ValueError as exc:
        raise RuntimeError(
            f"Environment variable '{name}' must be a number, got '{raw}'."
        ) from exc


def _require_origins(name: str) -> tuple[str, ...]:
    raw = _require_env(name)
    origins = tuple(origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip())
    if not origins:
        raise RuntimeError(f"Environment variable '{name}' must list at least one origin.")
    return origins


@dataclass(frozen=True)
class Settings:
    master_host: str
    master_port: int
    redis_url: str
    redis_task_queue_key: str
    database_url: str
    blender_path: str
    ffmpeg_path: str
    master_blender_version: str
    heartbeat_interval: int
    worker_timeout: int
    max_retries: int
    secret_key: str
    worker_api_key: str
    jwt_algorithm: str
    jwt_expire_minutes: int
    cors_origins: tuple[str, ...]
    max_upload_mb: int
    upload_dir: str
    frames_dir: str
    render_timeout_seconds: int
    render_memory_limit_mb: int
    log_level: str
    log_file: str
    scheduler_mode: str
    worker_max_cpu_percent: float
    worker_min_free_ram_gb: float
    metrics_retention_hours: int
    metrics_cleanup_interval_seconds: int
    ra_weight_benchmark: float
    ra_weight_free_cpu: float
    ra_weight_free_ram: float
    ra_weight_gpu: float
    ra_weight_queue: float
    ml_model_path: str
    ml_min_prediction_seconds: float
    ml_default_overhead_d_seconds: float
    ml_mape_epsilon: float
    ffprobe_path: str
    videos_dir: str
    heartbeat_check_interval: int
    task_timeout_min_seconds: int
    task_timeout_multiplier: float
    ffmpeg_timeout_seconds: int
    video_codec: str
    video_pix_fmt: str

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def resolved_upload_dir(self) -> Path:
        path = Path(self.upload_dir)
        return path if path.is_absolute() else (PROJECT_ROOT / path)

    @property
    def resolved_frames_dir(self) -> Path:
        path = Path(self.frames_dir)
        return path if path.is_absolute() else (PROJECT_ROOT / path)

    @property
    def resolved_videos_dir(self) -> Path:
        path = Path(self.videos_dir)
        return path if path.is_absolute() else (PROJECT_ROOT / path)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        master_host=_require_env("MASTER_HOST"),
        master_port=_require_int("MASTER_PORT"),
        redis_url=_require_env("REDIS_URL"),
        redis_task_queue_key=_require_env("REDIS_TASK_QUEUE_KEY"),
        database_url=_require_env("DATABASE_URL"),
        blender_path=_require_env("BLENDER_PATH"),
        ffmpeg_path=_require_env("FFMPEG_PATH"),
        master_blender_version=_require_env("MASTER_BLENDER_VERSION"),
        heartbeat_interval=_require_int("HEARTBEAT_INTERVAL"),
        worker_timeout=_require_int("WORKER_TIMEOUT"),
        max_retries=_require_int("MAX_RETRIES"),
        secret_key=_require_env("SECRET_KEY"),
        worker_api_key=_require_env("WORKER_API_KEY"),
        jwt_algorithm=_require_env("JWT_ALGORITHM"),
        jwt_expire_minutes=_require_int("JWT_EXPIRE_MINUTES"),
        cors_origins=_require_origins("CORS_ORIGINS"),
        max_upload_mb=_require_int("MAX_UPLOAD_MB"),
        upload_dir=_require_env("UPLOAD_DIR"),
        frames_dir=_require_env("FRAMES_DIR"),
        render_timeout_seconds=_require_int("RENDER_TIMEOUT_SECONDS"),
        render_memory_limit_mb=_require_int("RENDER_MEMORY_LIMIT_MB"),
        log_level=_require_env("LOG_LEVEL"),
        log_file=_require_env("LOG_FILE"),
        scheduler_mode=_require_env("SCHEDULER_MODE").lower(),
        worker_max_cpu_percent=_require_float("WORKER_MAX_CPU_PERCENT"),
        worker_min_free_ram_gb=_require_float("WORKER_MIN_FREE_RAM_GB"),
        metrics_retention_hours=_require_int("METRICS_RETENTION_HOURS"),
        metrics_cleanup_interval_seconds=_require_int("METRICS_CLEANUP_INTERVAL_SECONDS"),
        ra_weight_benchmark=_require_float("RA_WEIGHT_BENCHMARK"),
        ra_weight_free_cpu=_require_float("RA_WEIGHT_FREE_CPU"),
        ra_weight_free_ram=_require_float("RA_WEIGHT_FREE_RAM"),
        ra_weight_gpu=_require_float("RA_WEIGHT_GPU"),
        ra_weight_queue=_require_float("RA_WEIGHT_QUEUE"),
        ml_model_path=_require_env("ML_MODEL_PATH"),
        ml_min_prediction_seconds=_require_float("ML_MIN_PREDICTION_SECONDS"),
        ml_default_overhead_d_seconds=_require_float("ML_DEFAULT_OVERHEAD_D_SECONDS"),
        ml_mape_epsilon=_require_float("ML_MAPE_EPSILON"),
        ffprobe_path=_require_env("FFPROBE_PATH"),
        videos_dir=_require_env("VIDEOS_DIR"),
        heartbeat_check_interval=_require_int("HEARTBEAT_CHECK_INTERVAL"),
        task_timeout_min_seconds=_require_int("TASK_TIMEOUT_MIN_SECONDS"),
        task_timeout_multiplier=_require_float("TASK_TIMEOUT_MULTIPLIER"),
        ffmpeg_timeout_seconds=_require_int("FFMPEG_TIMEOUT_SECONDS"),
        video_codec=_require_env("VIDEO_CODEC"),
        video_pix_fmt=_require_env("VIDEO_PIX_FMT"),
    )
