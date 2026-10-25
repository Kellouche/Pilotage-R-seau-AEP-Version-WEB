"""
Package core.tasks : Tâches d'arrière-plan asynchrones (Simulations, Workflows, Analyses détaillées)
pour HydroPilot SaaS. Conforme à la Roadmap SaaS Phase 2 (Simulations asynchrones & scalabilité).
"""

from core.tasks.simulation_tasks import (
    execute_simulation_task,
    execute_auto_workflow_task,
    execute_detailed_analysis_task,
)

__all__ = [
    "execute_simulation_task",
    "execute_auto_workflow_task",
    "execute_detailed_analysis_task",
]
