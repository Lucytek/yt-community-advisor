"""Chiamate dirette alle API di YouTube (Data v3 e Analytics v2).
Sostituisce google-api-python-client (111 MB con i documenti di tutte le API Google) con poche righe di requests."""
from __future__ import annotations

import time

import requests

BASE = {
    "youtube": "https://www.googleapis.com/youtube/v3/",
    "youtubeAnalytics": "https://youtubeanalytics.googleapis.com/v2/",
}
_session = requests.Session()


class ApiError(Exception):
    """Errore restituito da un'API Google: status HTTP, motivo e messaggio."""

    def __init__(self, status: int, reason: str, message: str):
        super().__init__(f"{message} ({status} {reason})" if reason else f"{message} ({status})")
        self.status, self.reason, self.message = status, reason, message


def get(api: str, path: str, params: dict, key: str | None = None, creds=None, timeout: int = 30) -> dict:
    """GET su un'API Google. Usa la chiave API (dati pubblici) oppure le credenziali OAuth (dati privati).
    Riprova una volta in caso di errori temporanei (429, 5xx)."""
    p = {k: v for k, v in params.items() if v is not None}
    headers = {}
    if key:
        p["key"] = key
    if creds is not None:
        if not creds.valid:
            from google.auth.transport.requests import Request
            creds.refresh(Request())
        headers["Authorization"] = f"Bearer {creds.token}"
    for attempt in range(2):
        r = _session.get(BASE[api] + path, params=p, headers=headers, timeout=timeout)
        if r.status_code < 400:
            return r.json()
        if r.status_code in (429, 500, 502, 503, 504) and attempt == 0:
            time.sleep(2)
            continue
        try:
            err = r.json().get("error", {})
            reason = (err.get("errors") or [{}])[0].get("reason", "") or err.get("status", "")
            message = err.get("message", r.text[:200])
        except ValueError:
            reason, message = "", r.text[:200]
        raise ApiError(r.status_code, reason, message)
    raise ApiError(r.status_code, "", "errore temporaneo")
