"""Un'aggiunta personale, tenuta FUORI da questo repository: collega PinFlow al resto del tuo PC senza cambiare il codice pubblico.

`%LOCALAPPDATA%\\PinFlow\\estensione.txt` contiene il percorso intero di una cartella con un `__init__.py`; lì una funzione `aggiunta()`
restituisce un `Aggiunta`. Senza quel file non succede niente. Per smettere di usarla, al posto del percorso scrivi `nessuna`.
Il codice dell'aggiunta gira con i permessi dell'app: indica solo roba tua.

Se il file c'è ma l'aggiunta non parte, PinFlow si ferma: coi motori di serie una domanda riservata potrebbe finire a un servizio online."""
import importlib.util
import logging
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pinflow import impostazioni

__all__ = ["Aggiunta", "Cervello", "NonParte", "VERSIONE", "attiva", "azzera", "carica", "riservato", "usa"]

VERSIONE = 1  # cambia quando un'aggiunta scritta prima non andrebbe più bene
NOME_MODULO = "pinflow_estensione"
log = logging.getLogger("pinflow")
_MOTORE = ("trascrivi", "scalda", "stato", "prepara", "pezzo")
_AGENTE = ("chiedi", "comando")  # facoltative: prepara, conferma, chiudi
_CERVELLI = {"g", "p", "c"}


class NonParte(RuntimeError):
    """Il messaggio si mostra all'utente: mai percorsi, chiavi o testi."""


@dataclass(frozen=True)
class Cervello:
    nome: str  # nella barra, corto
    etichetta: str  # nelle impostazioni
    descrizione: str
    glifo: str  # un carattere di Segoe MDL2 Assets
    riservato: bool  # True = domande che restano in casa: correzione mai online, voce e lettura come scelto nelle Impostazioni (uscite.py)


@dataclass(frozen=True)
class Aggiunta:
    versione: int
    motore: object | None = None  # al posto di motore.py: trascrivi, scalda, stato, prepara, pezzo (e memoria_gb se serve)
    agente: object | None = None  # al posto di agente.py: chiedi, comando (e prepara, conferma, chiudi se servono)
    cervelli: dict[str, Cervello] = field(default_factory=dict)  # obbligatori tutti e tre se c'è `agente`
    voci: dict[str, tuple[Callable[[], object], dict[str, str]]] = field(default_factory=dict)  # motore ➜ (come si crea, etichette); senza `sul_pc = True` conta come online
    chiave_groq: Callable[[], str] | None = None
    cartella_note: Callable[[str], Path | None] | None = None  # «Chiamate», «Ritratti» ➜ dove; None = come di serie
    note_ritratto: Callable[[], list[tuple[str, str]]] | None = None  # le sole note che il ritratto può leggere


_NESSUNA = Aggiunta(VERSIONE)
_ora = _NESSUNA


def attiva() -> Aggiunta:
    return _ora


def riservato(cervello: object) -> bool:
    """Le domande per questo cervello restano sul PC? Di serie solo quelle per il motore locale.

    «m» è la risposta a un agente che ha fatto una domanda. Con un'aggiunta, un nome che non conosco vale come riservato."""
    if _ora.agente is None or not cervello or cervello == "m":
        return cervello == "g"
    c = _ora.cervelli.get(str(cervello))
    return c is None or c.riservato


def _controlla(a: object) -> Aggiunta:
    if not isinstance(a, Aggiunta):
        raise NonParte("L'aggiunta personale non è nel formato giusto.")
    if a.versione != VERSIONE:
        raise NonParte("L'aggiunta personale è scritta per un'altra versione di PinFlow.")
    for pezzo, servono, nome in ((a.motore, _MOTORE, "motore"), (a.agente, _AGENTE, "agente")):
        if pezzo is not None and (mancano := [f for f in servono if not callable(getattr(pezzo, f, None))]):
            raise NonParte(f"Nell'aggiunta personale manca qualcosa ({nome}: {', '.join(mancano)}).")
    if a.agente is not None and (set(a.cervelli) != _CERVELLI or not all(isinstance(c, Cervello) and isinstance(c.riservato, bool) for c in a.cervelli.values())):
        raise NonParte("L'aggiunta personale deve dire, per ogni cervello, se è riservato.")
    return a


def usa(a: Aggiunta) -> Aggiunta:
    global _ora
    _ora = _controlla(a)
    return _ora


def azzera() -> None:
    global _ora
    _ora = _NESSUNA


def _file() -> Path:
    return impostazioni.CARTELLA_DATI / "estensione.txt"


def _ricorda(c_e: bool) -> None:
    imp = impostazioni.carica()
    if imp["aggiunta"] is not c_e:
        impostazioni.salva(imp | {"aggiunta": c_e})


def carica(file: Path | None = None) -> bool:
    """True se c'è un'aggiunta ed è partita, False se non ce n'è nessuna. Qualunque altra cosa alza `NonParte`."""
    f = file or _file()
    try:
        riga = f.read_text(encoding="utf-8-sig").strip().strip('"')
    except FileNotFoundError:
        if impostazioni.carica()["aggiunta"]:  # l'ultima volta c'era: coi motori di serie le domande riservate cambierebbero strada
            raise NonParte("Manca il file che dice quale aggiunta personale usare (estensione.txt). Se non la vuoi più, crealo e scrivici: nessuna") from None
        return False
    except (OSError, ValueError) as e:
        raise NonParte("Non riesco a leggere quale aggiunta personale usare.") from e
    if riga.casefold() == "nessuna":
        _ricorda(False)
        return False
    casa = Path(riga)
    if not riga or not casa.is_absolute() or not (casa / "__init__.py").is_file():
        raise NonParte("Non trovo la cartella dell'aggiunta personale.")
    try:
        spec = importlib.util.spec_from_file_location(NOME_MODULO, casa / "__init__.py", submodule_search_locations=[str(casa)])
        modulo = importlib.util.module_from_spec(spec)
        sys.modules[NOME_MODULO] = modulo
        spec.loader.exec_module(modulo)
        usa(modulo.aggiunta())
    except NonParte:
        raise
    except Exception as e:  # noqa: BLE001  qualunque guasto ferma l'app: mai i motori di serie al posto dei tuoi
        log.error("aggiunta personale non partita", exc_info=True)
        raise NonParte("L'aggiunta personale ha un errore: i dettagli sono in dettatura.log.") from e
    _ricorda(True)
    log.info("aggiunta personale attiva")
    return True
