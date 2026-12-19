"""Small web server around the agent. Run: python -m paala.server"""

from __future__ import annotations

import logging
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, profiles
from .weather import WeatherError

STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    threading.Thread(target=agent.warm_up, daemon=True).start()
    yield


app = FastAPI(title="Paala Alert", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class Farmer(BaseModel):
    id: str = Field(pattern=r"^[0-9a-f]{24}$")
    demo: bool = False


class Spoken(Farmer):
    text: str = Field(min_length=1, max_length=300)


class Tapped(Farmer):
    place: str = Field(min_length=2, max_length=60)
    crop: agent.Crop
    stage: agent.Stage


@app.exception_handler(WeatherError)
@app.exception_handler(ValueError)
async def forecast_failed(_: Request, exc: Exception):
    logging.getLogger("paala").warning("%s", exc)
    return JSONResponse({"detail": "मौसम की जानकारी नहीं मिल पाई। थोड़ी देर में फिर कोशिश कीजिए।"}, status_code=502)


def confirmed(farmer_id: str) -> None:
    if not (profiles.load(farmer_id) or {}).get("confirmed"):
        raise HTTPException(409, "पहले अपना गाँव और फसल बताइए।")


@app.get("/")
def page():
    return FileResponse(STATIC / "index.html")


@app.post("/api/start")
def start(farmer: Farmer):
    return {"confirmed": bool((profiles.load(farmer.id) or {}).get("confirmed"))}


@app.post("/api/onboard")
def onboard(body: Spoken):
    return agent.onboard(body.id, body.text)


@app.post("/api/profile")
def tapped(body: Tapped):
    try:
        return agent.onboard_by_tap(body.id, body.place, body.crop, body.stage)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/confirm")
def confirm(farmer: Farmer):
    profile = profiles.load(farmer.id) or {}
    if not {"place", "latitude", "longitude", "crop", "stage"} <= profile.keys():
        raise HTTPException(409, "पहले अपना गाँव और फसल बताइए।")
    profiles.save(farmer.id, {**profile, "confirmed": True})
    return {"confirmed": True}


@app.post("/api/alert")
def alert(farmer: Farmer, later: BackgroundTasks):
    confirmed(farmer.id)
    later.add_task(agent.prime, "question")
    return agent.tonight(farmer.id, farmer.demo)


@app.post("/api/ask")
def ask(body: Spoken):
    confirmed(body.id)
    return agent.answer(body.id, body.text, body.demo)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8000")), log_level="warning")
