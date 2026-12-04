import os


def database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is required")
    return url


def api_token() -> str | None:
    return os.getenv("NUTRITION_API_TOKEN") or None


def frontend_origins() -> list[str]:
    value = os.getenv("FRONTEND_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173")
    return [origin.strip() for origin in value.split(",") if origin.strip()]
