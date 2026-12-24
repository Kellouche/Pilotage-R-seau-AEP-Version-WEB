"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Identité du processus qui mène un calcul (machine, numéro, heure de démarrage). Elle permet de
        savoir, sans attendre la fin du délai d'inactivité, qu'un calcul a perdu son processus (serveur ou
        worker redémarré). L'heure de démarrage écarte un numéro de processus réattribué entre-temps.
        En cas de doute (autre machine, système non pris en charge, accès refusé), le processus est tenu
        pour vivant : seul le délai d'inactivité tranche alors. Aucun calcul hydraulique ici.
"""

import os
import socket
from typing import Any, Optional

TOLERANCE_DEBUT_S = 1.0
_EPOQUE_WINDOWS_S = 11644473600   # secondes entre 1601-01-01 (FILETIME) et 1970-01-01


class ProcessusAbsent(Exception):
    """Aucun processus vivant ne porte ce numéro."""


def _debut_windows(pid: int) -> Optional[float]:
    import ctypes
    from ctypes import wintypes

    noyau = ctypes.WinDLL('kernel32', use_last_error=True)
    noyau.OpenProcess.restype = ctypes.c_void_p
    noyau.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    noyau.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
    noyau.GetProcessTimes.argtypes = [ctypes.c_void_p] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    noyau.CloseHandle.argtypes = [ctypes.c_void_p]
    poignee = noyau.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
    if not poignee:
        if ctypes.get_last_error() == 87:   # ERROR_INVALID_PARAMETER : ce numéro n'existe pas
            raise ProcessusAbsent(pid)
        return None                          # accès refusé : il existe, heure inconnue
    try:
        code = wintypes.DWORD()
        if noyau.GetExitCodeProcess(poignee, ctypes.byref(code)) and code.value != 259:   # STILL_ACTIVE
            raise ProcessusAbsent(pid)
        temps = [wintypes.FILETIME() for _ in range(4)]
        if not noyau.GetProcessTimes(poignee, *[ctypes.byref(t) for t in temps]):
            return None
        creation = (temps[0].dwHighDateTime << 32) | temps[0].dwLowDateTime
        return creation / 1e7 - _EPOQUE_WINDOWS_S
    finally:
        noyau.CloseHandle(poignee)


def _debut_linux(pid: int) -> Optional[float]:
    try:
        stat = open(f'/proc/{pid}/stat', encoding='ascii', errors='replace').read()
    except FileNotFoundError:
        raise ProcessusAbsent(pid) from None
    champs = stat.rsplit(')', 1)[1].split()   # le nom du programme peut contenir des espaces
    if champs[0] in ('Z', 'X'):               # zombie ou mort
        raise ProcessusAbsent(pid)
    for ligne in open('/proc/stat', encoding='ascii'):
        if ligne.startswith('btime '):
            return int(ligne.split()[1]) + int(champs[19]) / os.sysconf('SC_CLK_TCK')
    return None


def debut_processus(pid: int) -> Optional[float]:
    """Heure de démarrage (secondes depuis 1970) ; None si inconnue ; ProcessusAbsent s'il n'existe pas."""
    try:
        if os.name == 'nt':
            return _debut_windows(pid)
        if os.path.isdir('/proc/self'):
            return _debut_linux(pid)
    except ProcessusAbsent:
        raise
    except Exception:
        return None
    return None


_identite: dict[str, Any] = {}


def identite_courante() -> dict[str, Any]:
    """Identité du processus courant, recalculée après un fork (gunicorn)."""
    if _identite.get('pid') != os.getpid():
        try:
            debut = debut_processus(os.getpid())
        except ProcessusAbsent:
            debut = None
        _identite.clear()
        _identite.update(hote=socket.gethostname(), pid=os.getpid(),
                         debut=round(debut, 2) if debut is not None else None)
    return dict(_identite)


def processus_disparu(identite: Any) -> bool:
    """Vrai seulement si le processus décrit, sur cette machine, n'existe certainement plus."""
    if not isinstance(identite, dict) or identite.get('hote') != socket.gethostname():
        return False
    try:
        pid = int(identite.get('pid'))
    except (TypeError, ValueError):
        return False
    try:
        debut = debut_processus(pid)
    except ProcessusAbsent:
        return True
    attendu = identite.get('debut')
    if debut is None or not isinstance(attendu, (int, float)):
        return False
    return abs(debut - attendu) > TOLERANCE_DEBUT_S   # même numéro, autre processus
