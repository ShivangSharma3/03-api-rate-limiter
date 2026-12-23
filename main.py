from pathlib import Path

from fastapi.staticfiles import StaticFiles

from rate_limiter.api import create_app

app = create_app()

app.mount("/ui", StaticFiles(directory=Path(__file__).parent / "frontend", html=True), name="ui")
