from pathlib import Path

from fastapi.staticfiles import StaticFiles

from rate_limiter.api import create_app

app = create_app()

app.mount("/ui", StaticFiles(directory=Path(__file__).resolve().parents[1] / "frontend", html=True), name="ui")
