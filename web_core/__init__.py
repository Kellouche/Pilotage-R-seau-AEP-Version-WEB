"""
Package web_core : Déclaration et exportation des Blueprints Flask HydroPilot.
"""

from web_core.web_routes_admin import bp_admin
from web_core.web_routes_arret import bp_arret
from web_core.web_routes_incendie import bp_incendie
from web_core.web_routes_auth import bp_auth
from web_core import web_routes_adresse  # noqa: F401  (ajoute sa route à bp_auth)
from web_core.web_routes_avis import bp_avis
from web_core.web_routes_export import bp_export
from web_core.web_routes_galerie import bp_galerie
from web_core.web_routes_misc import bp_misc
from web_core.web_routes_network import bp_network
from web_core.web_routes_organization import bp_organization
from web_core.web_routes_outputs import bp_outputs
from web_core.web_routes_profils import bp_profils
from web_core.web_routes_projects import bp_projects
from web_core.web_routes_qualite import bp_qualite
from web_core.web_routes_report import bp_report
from web_core.web_routes_secheresse import bp_secheresse
from web_core.web_routes_simulation import bp_simulation
from web_core.web_routes_terrain import bp_terrain
from web_core.web_routes_units import bp_units
from web_core.web_routes_workflow import bp_workflow

ALL_BLUEPRINTS = (
    bp_auth,
    bp_misc,
    bp_projects,
    bp_simulation,
    bp_workflow,
    bp_report,
    bp_outputs,
    bp_galerie,
    bp_arret,
    bp_incendie,
    bp_secheresse,
    bp_avis,
    bp_profils,
    bp_qualite,
    bp_network,
    bp_export,
    bp_units,
    bp_terrain,
    bp_organization,
    bp_admin,
)

__all__ = [
    "bp_auth",
    "bp_misc",
    "bp_projects",
    "bp_simulation",
    "bp_workflow",
    "bp_report",
    "bp_outputs",
    "bp_galerie",
    "bp_arret",
    "bp_incendie",
    "bp_secheresse",
    "bp_avis",
    "bp_profils",
    "bp_qualite",
    "bp_network",
    "bp_export",
    "bp_units",
    "bp_terrain",
    "bp_organization",
    "bp_admin",
    "ALL_BLUEPRINTS",
]
