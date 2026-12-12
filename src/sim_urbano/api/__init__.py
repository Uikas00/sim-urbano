"""Camada de API FastAPI e serving estatico do Simulador Urbano."""

from sim_urbano.api.app import app, create_app

__all__ = ["app", "create_app"]
