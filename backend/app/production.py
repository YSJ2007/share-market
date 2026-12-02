"""Serve the built ECG web application and its API from one address."""

from pathlib import Path

from fastapi import Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .main import app


dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
index = dist / "index.html"
if not index.is_file():
    raise RuntimeError("Build frontend/dist before starting the production server.")


def home(_: Request) -> FileResponse:
    return FileResponse(index, headers={"Cache-Control": "no-cache"})


for page in ("/", "/markets", "/watchlist", "/history", "/news", "/stocks/{market}/{symbol}"):
    app.add_route(page, home, methods=["GET", "HEAD"], include_in_schema=False)

app.mount("/", StaticFiles(directory=dist), name="frontend")
