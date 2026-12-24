"""l'app per Windows: icona sul desktop e «Avvia con Windows» (collegamento in Esecuzione automatica)."""
import logging
import struct
import sys
import tempfile
from pathlib import Path

from pinflow.barra_disegno import Tela, disegna_icona
from pinflow.impostazioni import CARTELLA_DATI

__all__ = ["NOME", "avvio_attivo", "crea_desktop", "crea_ico", "imposta_avvio", "installa", "ico_da_png", "disinstalla"]

log = logging.getLogger("pinflow")
NOME = "PinFlow"
AVVIA = Path(__file__).resolve().parent / "avvia.py"
ICONA = CARTELLA_DATI / "pinflow.ico"
LATI = (16, 32, 48, 256)


def ico_da_png(immagini: list[tuple[int, bytes]]) -> bytes:
    """File .ico con immagini PNG dentro: Windows le legge da Vista in poi."""
    testa = struct.pack("<HHH", 0, 1, len(immagini))
    posizione = len(testa) + 16 * len(immagini)
    voci, corpi = b"", b""
    for lato, png in immagini:
        misura = 0 if lato >= 256 else lato  # nel formato, 0 vuol dire 256
        voci += struct.pack("<BBBBHHII", misura, misura, 0, 0, 1, 32, len(png), posizione)
        corpi += png
        posizione += len(png)
    return testa + voci + corpi


def crea_ico(percorso: Path = ICONA) -> Path:
    immagini = []
    with tempfile.TemporaryDirectory() as cartella:
        for lato in LATI:
            tela = Tela(lato, lato)
            disegna_icona(tela, lato)
            f = Path(cartella) / f"{lato}.png"
            tela.salva_png(f)
            tela.chiudi()
            immagini.append((lato, f.read_bytes()))
    percorso.parent.mkdir(parents=True, exist_ok=True)
    percorso.write_bytes(ico_da_png(immagini))
    return percorso


def _shell(shell=None):
    if shell is not None:
        return shell
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()  # l'interruttore arriva dal thread del pannello: ogni thread deve chiederlo
    return win32com.client.Dispatch("WScript.Shell")


def _collegamento(cartella: str, shell=None) -> Path:
    # Chiede a Windows dove stanno davvero: il Desktop può essere spostato su OneDrive
    return Path(_shell(shell).SpecialFolders(cartella)) / f"{NOME}.lnk"


def _lanciatore() -> str:
    """Il Python che ha installato PinFlow, senza finestra nera. Percorso intero, mai cercato: il collegamento resta."""
    return str(Path(sys.executable).with_name("pythonw.exe"))


def _crea(percorso: Path, argomenti: str, shell=None) -> None:
    pyw = _lanciatore()
    if not ICONA.exists():
        crea_ico()
    c = _shell(shell).CreateShortcut(str(percorso))
    c.TargetPath = pyw
    c.Arguments = f'"{AVVIA}"{argomenti}'
    c.WorkingDirectory = str(AVVIA.parent)
    c.IconLocation = str(ICONA)
    c.Description = "PinFlow, dettatura locale"
    c.Save()


def crea_desktop(shell=None) -> Path:
    """Dal desktop l'app apre anche la dashboard: si vede subito che è partita."""
    f = _collegamento("Desktop", shell)
    _crea(f, " --apri", shell)
    return f


def avvio_attivo(shell=None) -> bool:
    try:
        return _collegamento("Startup", shell).exists()
    except Exception:
        log.warning("avvio con Windows: stato non letto", exc_info=True)
        return False


def imposta_avvio(attivo: bool, shell=None) -> bool:
    """All'accesso parte in silenzio, senza finestre. Restituisce lo stato vero dopo la modifica."""
    try:
        f = _collegamento("Startup", shell)
        if attivo:
            _crea(f, "", shell)
        else:
            f.unlink(missing_ok=True)
    except Exception:
        log.warning("avvio con Windows: non cambiato", exc_info=True)
    return avvio_attivo(shell)


def installa(shell=None) -> None:
    crea_ico()
    crea_desktop(shell)
    imposta_avvio(True, shell)


def disinstalla(shell=None) -> None:
    _collegamento("Desktop", shell).unlink(missing_ok=True)
    imposta_avvio(False, shell)
