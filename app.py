#!/usr/bin/env python3
"""
HydroPilot Web Dashboard
Interface web pour l'analyse hydraulique des réseaux AEP.

Point d'entrée principal utilisant l'Application Factory (hydropilot.create_app).
"""

import os
import tempfile
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("MPLCONFIGDIR", os.path.join(tempfile.gettempdir(), "matplotlib"))

from dotenv import load_dotenv
if os.environ.get("HYDROPILOT_ENV_CHARGE") != "1":
    load_dotenv(override=True)

import logging

from hydropilot import create_app

# Exports de rétro-compatibilité pour la suite de tests et les scripts existants
from core.inp_parser import load_network
from core.critical_paths import (
    find_critical_paths,
    build_critical_paths_geo,
    build_critical_paths_list,
)
from core.results_manager import load_results, ResultsNotFoundError
from web_core.web_routes_export import export_csv_data

# Instance par défaut de l'application
app = create_app()

logger = logging.getLogger("hydropilot")


def log_error(msg):
    logger.error(msg)


def log_warning(msg):
    logger.warning(msg)


def log_info(msg):
    logger.info(msg)


def log_debug(msg):
    logger.debug(msg)


if __name__ == '__main__':
    logger.info("Démarrage de HydroPilot Web Dashboard (SaaS App Factory)")
    host = '0.0.0.0'
    port = int(os.environ.get('PORT') or 5000)
    debug_mode = app.config.get('DEBUG', False)
    logger.info("Accès : http://localhost:%s (debug=%s)", port, debug_mode)
    app.run(debug=debug_mode, host=host, port=port)
