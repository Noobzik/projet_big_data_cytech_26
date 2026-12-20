"""Configuration du logging du projet."""

import logging

from machine_learning_exercice5.config import ROOT, ConfigController

config = ConfigController.get_config(ROOT / "config.yaml")


def setup_logging() -> None:
    """Réglage du logging, à appeler une fois dans chaque point d'entrée."""
    log_config = config.get("logging", {})
    logging.basicConfig(
        level=log_config.get("level", "INFO"),
        format=log_config.get("format"),
    )
