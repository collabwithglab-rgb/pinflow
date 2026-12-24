"""riconosce quando inizia e finisce una chiamata: logica pura più un thread leggero che controlla ogni 2 s.

Conta solo un elenco di app di chiamata: i giochi usano il microfono ma non chiedono niente, e neanche la dettatura stessa.
"""
import logging
import re
import threading
import time
from collections.abc import Callable
from typing import NamedTuple

from pinflow import chiamate_win

__all__ = ["APP_CHIAMATA", "BROWSER", "AppChiamata", "NOMI_APP", "Osservatore", "in_corso", "riconosci"]

log = logging.getLogger("pinflow")
APP_CHIAMATA = {"discord.exe": "Discord", "zoom.exe": "Zoom", "ms-teams.exe": "Teams", "teams.exe": "Teams",
                "whatsapp.exe": "WhatsApp", "whatsapp.root.exe": "WhatsApp", "telegram.exe": "Telegram",
                "slack.exe": "Slack", "skype.exe": "Skype"}
BROWSER = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"}
_TITOLI = (("Meet", re.compile(r"\bmeet\b", re.I)), ("Teams", re.compile(r"\bteams\b", re.I)),
           ("Zoom", re.compile(r"\bzoom\b", re.I)), ("WhatsApp", re.compile(r"\bwhatsapp\b", re.I)),
           ("Discord", re.compile(r"\bdiscord\b", re.I)), ("Jitsi", re.compile(r"\bjitsi\b", re.I)))
NOMI_APP = sorted(set(APP_CHIAMATA.values()) | {nome for nome, _ in _TITOLI}, key=str.lower)
OGNI_S = 2.0
MINIMO_INIZIO_S = 3.0  # un microfono acceso un attimo non è una chiamata
PAUSA_FINE_S = 8.0  # alcune app chiudono il microfono per un momento quando ti silenzi


class AppChiamata(NamedTuple):
    nome: str
    percorso: str


def riconosci(percorsi: list[str], titoli_di: Callable[[str], list[str]]) -> AppChiamata | None:
    """La prima app di chiamata tra i programmi col microfono aperto. Il browser conta solo se un titolo lo conferma."""
    for p in percorsi:
        exe = p.rsplit("\\", 1)[-1].lower()
        if exe in APP_CHIAMATA:
            return AppChiamata(APP_CHIAMATA[exe], p)
    for p in percorsi:
        exe = p.rsplit("\\", 1)[-1].lower()
        if exe in BROWSER:
            for titolo in titoli_di(exe):
                for nome, regola in _TITOLI:
                    if regola.search(titolo):
                        return AppChiamata(nome, p)
    return None


def in_corso(corrente: AppChiamata | None, percorsi: list[str], titoli_di: Callable[[str], list[str]]) -> AppChiamata | None:
    """Una chiamata già riconosciuta dura finché quel programma tiene il microfono: nel browser il titolo cambia con la scheda."""
    if corrente is not None and corrente.percorso in percorsi:
        return corrente
    return riconosci(percorsi, titoli_di)


class Osservatore:
    """Chiama su_inizio(app) una volta per chiamata e su_fine(app, secondi) quando finisce. A worker fermo: mai eccezioni."""

    def __init__(self, su_inizio: Callable[[AppChiamata], None], su_fine: Callable[[AppChiamata, float], None],
                 leggi: Callable[[], AppChiamata | None] | None = None) -> None:
        self.su_inizio, self.su_fine, self._leggi = su_inizio, su_fine, leggi
        self.corrente: AppChiamata | None = None
        self._candidata: AppChiamata | None = None
        self._t_candidata = self._t_inizio = self._t_ultimo = 0.0
        self._ferma = threading.Event()
        self._thread = threading.Thread(target=self._gira, name="pinflow-chiamate", daemon=True)

    def passo(self, app: AppChiamata | None, ora: float) -> None:
        if self.corrente is None:
            if app is None:
                self._candidata = None
            elif self._candidata is None or self._candidata.nome != app.nome:
                self._candidata, self._t_candidata = app, ora
            elif ora - self._t_candidata >= MINIMO_INIZIO_S:
                self.corrente, self._candidata = app, None
                self._t_inizio = self._t_candidata
                self._t_ultimo = ora
                self.su_inizio(app)
        elif app is not None and app.nome == self.corrente.nome:
            self._t_ultimo = ora
        elif ora - self._t_ultimo >= PAUSA_FINE_S:
            finita, self.corrente = self.corrente, None
            self.su_fine(finita, self._t_ultimo - self._t_inizio)

    def avvia(self) -> None:
        self._thread.start()

    def ferma(self) -> None:
        self._ferma.set()

    def _gira(self) -> None:
        leggi = self._leggi
        if leggi is None:
            try:
                enum = chiamate_win.avvia_com()
            except Exception:
                log.warning("chiamate: controllo del microfono non disponibile", exc_info=True)
                return
            leggi = lambda: in_corso(self.corrente, chiamate_win.programmi_attivi(enum), chiamate_win.titoli_di)  # noqa: E731
        avvisato = False
        while not self._ferma.wait(OGNI_S):
            try:
                self.passo(leggi(), time.monotonic())
                avvisato = False
            except Exception:
                if not avvisato:  # una volta sola: ogni 2 s riempirebbe il log
                    log.warning("chiamate: controllo non riuscito", exc_info=True)
                avvisato = True
