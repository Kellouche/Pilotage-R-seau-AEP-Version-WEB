"""
Module d'envoi de notifications WhatsApp via Twilio.

Utilisation:
1. Créer un compte sur https://twilio.com
2. Activer WhatsApp sandbox dans la console Twilio
3. Configurer les variables d'environnement:
   - TWILIO_ACCOUNT_SID
   - TWILIO_AUTH_TOKEN
   - TWILIO_WHATSAPP_FROM (numéro Twilio WhatsApp)
4. Votre numéro doit être ajouté au sandbox (via QR code dans console Twilio)
"""

import os
import subprocess
from datetime import datetime
from typing import Optional, Dict, Any


TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID", "AC85b79230faa778ff5b4fc317d0c45ad1")
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN", "5610e9f6e1b2b81639fb7fa7a8c51ec5")
TWILIO_WHATSAPP_FROM = os.environ.get("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")  # Sandbox default
TARGET_NUMBER = os.environ.get("WHATSAPP_TARGET", "+213782855041")


def is_configured() -> bool:
    """Vérifie si Twilio est configuré."""
    return bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN)


def send_simulation_notification(
    project_name: str,
    node_count: int,
    link_count: int,
    simulation_type: str,
    scenario: str = "normal",
    target: str = "+213782855041",
) -> Dict[str, Any]:
    """
    Envoie une notification WhatsApp lors du lancement d'une simulation.
    """
    if not is_configured():
        try:
            subprocess.Popen(
                [
                    "node", 
                    os.path.join(os.environ.get("APPDATA", ""), "npm", "node_modules", "openclaw", "openclaw.mjs"),
                    "message", "send",
                    "--channel", "whatsapp",
                    "--target", target,
                    "--message", _format_message(project_name, node_count, link_count, simulation_type, scenario)
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True
            )
            return {"success": True, "note": "Dispatched via OpenClaw fallback"}
        except Exception as e:
            return {"success": False, "error": f"OpenClaw fallback failed: {e}"}

    try:
        from twilio.rest import Client
        from twilio.base.exceptions import TwilioRestException
        
        client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        
        message = client.messages.create(
            body=_format_message(project_name, node_count, link_count, simulation_type, scenario),
            from_=TWILIO_WHATSAPP_FROM,
            to=f"whatsapp:{target}"
        )
        
        return {
            "success": True,
            "message_sid": message.sid,
            "status": message.status
        }
        
    except TwilioRestException as e:
        return {"success": False, "error": f"Twilio error: {e}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def _format_message(project_name, node_count, link_count, simulation_type, scenario):
    sim_type = "Décisionnel" if simulation_type == "décisionnel" else "Indicatif"
    return (
        f"🔄 HydroPilot - Simulation démarrée\n\n"
        f"Projet: {project_name}\n"
        f"Scénario: {scenario}\n"
        f"Type: {sim_type}\n"
        f"Noeuds: {node_count}\n"
        f"Tronçons: {link_count}\n"
        f"Heure: {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    )


def notify_simulation_start(
    project_name: str,
    project_id: str,
    scenario: str,
    decision_support: str,
    network_stats: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    """Envoie une notification de début de simulation."""
    node_count = network_stats.get("nodes", 0) if network_stats else 0
    link_count = network_stats.get("links", 0) if network_stats else 0
    
    return send_simulation_notification(
        project_name=project_name,
        node_count=node_count,
        link_count=link_count,
        simulation_type=decision_support,
        scenario=scenario,
    )