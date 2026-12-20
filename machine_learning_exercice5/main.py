"""Point d'entrée global : données, modèles puis application Streamlit."""

import logging
import subprocess
import sys
from pathlib import Path

from machine_learning_exercice5.data_pipeline import main as run_data
from machine_learning_exercice5.logger import setup_logging
from machine_learning_exercice5.model_pipeline import main as run_model

STREAMLIT_APP = Path(__file__).with_name("streamlit_app.py")

logger = logging.getLogger(__name__)


def run_streamlit() -> None:
    """Lancer l'application Streamlit (bloquant jusqu'à Ctrl+C)."""
    command = [sys.executable, "-m", "streamlit", "run", str(STREAMLIT_APP)]
    logger.info("Lancement de Streamlit : %s", STREAMLIT_APP.name)
    try:
        subprocess.run(command, check=True)
    except KeyboardInterrupt:
        logger.info("Streamlit arrêté")


def main() -> None:
    """Exécuter dans l'ordre le pipeline de données, celui des modèles, puis Streamlit."""
    setup_logging()

    logger.info("Étape 1/3 : pipeline de données")
    run_data()

    logger.info("Étape 2/3 : pipeline des modèles")
    run_model()

    logger.info("Étape 3/3 : application Streamlit")
    run_streamlit()


if __name__ == "__main__":
    main()
