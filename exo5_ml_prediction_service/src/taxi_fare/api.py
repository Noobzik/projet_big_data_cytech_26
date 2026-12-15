"""API web de devis : ``uv run uvicorn taxi_fare.api:app --port 8000``.

Points d'entrée :

- ``GET /health`` : état du service et description du modèle chargé ;
- ``POST /predict`` : prix estimé d'une course ;
- ``POST /predict/batch`` : prix estimés de plusieurs courses (1000 au
  plus par appel).

Documentation interactive générée par FastAPI : ``/docs``.

Le modèle est celui écrit par ``train.py`` (``artifacts/model.joblib``),
ou celui donné par la variable d'environnement ``TAXI_FARE_MODEL``. Il est
chargé une seule fois, au démarrage du service. Les demandes sont validées
deux fois : par pydantic (types et bornes, erreur 422 avec le champ en
cause), puis par :class:`~taxi_fare.schema.TripRequestSchema`, comme dans
``predict.py``.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import pandas as pd
import pandera.errors
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from taxi_fare.predict import load_bundle, predict_prices
from taxi_fare.train import DEFAULT_OUTPUT, MODEL_FILE

MODEL_ENV = "TAXI_FARE_MODEL"
MAX_BATCH = 1000
NEW_YORK = ZoneInfo("America/New_York")


class TripRequest(BaseModel):
    """Une demande de devis : ce qu'on sait avant le départ."""

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "pickup_datetime": "2025-03-14T18:30:00",
        "pu_location_id": 161,
        "do_location_id": 132,
        "trip_distance": 17.5,
        "passenger_count": 1,
        "ratecode_id": 2,
        "vendor_id": 2,
        "flex_fare": False,
    }]})

    pickup_datetime: datetime = Field(
        description="date et heure de prise en charge (heure de New York)")
    pu_location_id: int = Field(ge=1, le=265, description="zone TLC de départ")
    do_location_id: int = Field(ge=1, le=265,
                                description="zone TLC d'arrivée")
    trip_distance: float = Field(gt=0, le=500,
                                 description="distance prévue en miles")
    passenger_count: int | None = Field(default=1, ge=0, le=9)
    ratecode_id: Literal[1, 2, 3, 4, 5, 6, 99] = Field(
        default=1, description="1 standard, 2 JFK, 3 Newark, 4 Nassau/"
                               "Westchester, 5 négocié, 6 groupe")
    vendor_id: Literal[1, 2, 6, 7] = 2
    flex_fare: bool = Field(default=False,
                            description="prix fixé à la réservation")

    @field_validator("pickup_datetime")
    @classmethod
    def _heure_de_new_york(cls, value: datetime) -> datetime:
        """Ramène une date avec fuseau à l'heure locale de New York."""
        if value.tzinfo is not None:
            value = value.astimezone(NEW_YORK).replace(tzinfo=None)
        return value


class Quote(BaseModel):
    """Devis d'une course."""

    prix_estime: float = Field(description="prix hors pourboire, en dollars")
    devise: str = "USD"
    modele: str


class BatchQuote(BaseModel):
    """Devis de plusieurs courses, dans l'ordre des demandes."""

    prix_estimes: list[float]
    devise: str = "USD"
    modele: str


def _requests_frame(requests: list[TripRequest]) -> pd.DataFrame:
    """Convertit des demandes en DataFrame au format de la demande."""
    frame = pd.DataFrame([r.model_dump() for r in requests])
    frame["pickup_datetime"] = pd.to_datetime(frame["pickup_datetime"])
    frame["passenger_count"] = frame["passenger_count"].astype("Int32")
    return frame


def create_app(model_path: Path | None = None) -> FastAPI:
    """Construit l'application FastAPI.

    Parameters
    ----------
    model_path : pathlib.Path, optional
        Modèle à servir. Par défaut : ``TAXI_FARE_MODEL``, sinon
        ``artifacts/model.joblib``.

    Returns
    -------
    fastapi.FastAPI
        Application prête à être servie par uvicorn.
    """
    path = Path(model_path or os.environ.get(MODEL_ENV)
                or DEFAULT_OUTPUT / MODEL_FILE)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            app.state.bundle = load_bundle(path)
            app.state.error = None
        except FileNotFoundError as error:
            app.state.bundle = None
            app.state.error = str(error)
        yield

    app = FastAPI(
        title="Devis taxi jaune NYC",
        description="Prix estimé (hors pourboire) d'une course, avant le "
                    "départ. Exo 5 du projet Big Data.",
        version="0.1.0",
        lifespan=lifespan,
    )

    def bundle_of(request: Request) -> dict:
        bundle = request.app.state.bundle
        if bundle is None:
            raise HTTPException(status_code=503,
                                detail=request.app.state.error)
        return bundle

    def quote(requests: list[TripRequest], bundle: dict) -> list[float]:
        try:
            prices = predict_prices(_requests_frame(requests), bundle)
        except pandera.errors.SchemaError as error:
            raise HTTPException(status_code=422, detail=str(error))
        return prices.tolist()

    @app.get("/", include_in_schema=False)
    def home() -> RedirectResponse:
        """Redirige vers la documentation interactive."""
        return RedirectResponse("/docs")

    @app.get("/health")
    def health(request: Request) -> dict:
        """État du service et description du modèle chargé."""
        bundle = bundle_of(request)
        meta = bundle.get("metadata", {})
        rmse = meta.get("test_metrics", {}).get("rmse")
        return {
            "status": "ok",
            "modele": meta.get("model"),
            "entraine_le": meta.get("trained_at"),
            "mois_entrainement": meta.get("train_months"),
            "rmse_test": None if rmse is None else round(rmse, 2),
        }

    @app.post("/predict", response_model=Quote)
    def predict_one(trip: TripRequest, request: Request) -> Quote:
        """Prix estimé d'une course."""
        bundle = bundle_of(request)
        price = quote([trip], bundle)[0]
        return Quote(prix_estime=price,
                     modele=bundle["metadata"].get("model", "?"))

    @app.post("/predict/batch", response_model=BatchQuote)
    def predict_many(trips: list[TripRequest],
                     request: Request) -> BatchQuote:
        """Prix estimés de plusieurs courses (1000 au plus)."""
        if not trips or len(trips) > MAX_BATCH:
            raise HTTPException(
                status_code=422,
                detail=f"entre 1 et {MAX_BATCH} demandes par appel")
        bundle = bundle_of(request)
        return BatchQuote(prix_estimes=quote(trips, bundle),
                          modele=bundle["metadata"].get("model", "?"))

    return app


app = create_app()
