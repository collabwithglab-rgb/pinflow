"""Avvio: `python -m dettatura`. In più `consiglia` (che modello conviene qui) e `cerca <parole>`, senza aprire niente."""
import argparse
import logging
import logging.handlers
import sys

from dettatura import cerca, config, hardware, modelli

__all__ = ["main"]


def _consiglia(lingua: str) -> None:
    pc = hardware.guarda(config.MODELLI)
    scheda = pc["scheda"]
    video = f"{scheda['nome']} {scheda['mb'] / 1024:.0f} GB" if scheda else "nessuna scheda NVIDIA"
    print(f"{pc['sistema']} · {pc['fili']} fili · {pc['ram_mb'] / 1024:.0f} GB RAM · {video}")
    esito = modelli.consiglia(pc, lingua)
    for m in esito["modelli"]:
        attesa = f"~{m['attesa_s']} s" if m["attesa_s"] else "da provare"
        print(f"{'->' if m['id'] == esito['scelto'] else '  '} {m['id']:18} {m['mb']:5} MB  {m['dove']:4} {attesa:>8}  {m['giudizio']}")


def _acceso() -> int:
    if sys.platform != "win32":
        print("Per ora la dettatura funziona solo su Windows; `consiglia` e `cerca` funzionano ovunque.")
        return 1
    from dettatura.app import App
    from dettatura.barra import TESTI, Barra
    from dettatura.pannello import Pannello
    from dettatura.vassoio import Vassoio, sveglia_l_altra
    if sveglia_l_altra():
        return 0
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    config.CARTELLA.mkdir(parents=True, exist_ok=True)
    registro = logging.handlers.RotatingFileHandler(config.CARTELLA / "dettatura.log", maxBytes=200_000, backupCount=1, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[registro], format="%(asctime)s %(levelname)s %(message)s")
    lingua = config.carica()["lingua"]
    barra = Barra(lingua)
    app = App(barra.stato_nuovo)
    pannello = Pannello(app)

    def esci() -> None:
        app.chiudi()
        barra.stato_nuovo("esci")
    Vassoio(pannello.apri, esci, TESTI.get(lingua, TESTI["en"])).avvia()
    app.avvia()
    if not app.modello_pronto():
        pannello.apri()  # prima volta: si parte dal consiglio
    barra.gira()
    return 0


def main(argomenti=None) -> int:
    for uscita in (sys.stdout, sys.stderr):
        if uscita is not None and hasattr(uscita, "reconfigure"):
            uscita.reconfigure(encoding="utf-8", errors="replace")
    a = argparse.ArgumentParser(prog="dettatura")
    a.add_argument("cosa", nargs="?", choices=("avvia", "consiglia", "cerca"), default="avvia")
    a.add_argument("parole", nargs="*")
    a.add_argument("--lingua", choices=config.LINGUE, default=None)
    v = a.parse_args(argomenti)
    if v.cosa == "consiglia":
        _consiglia(v.lingua or config.carica()["lingua"])
        return 0
    if v.cosa == "cerca":
        pc = hardware.guarda(config.MODELLI)
        for m in cerca.cerca(" ".join(v.parole) or "whisper"):
            scheda = cerca.dettagli(m["repo"])
            if scheda:
                r = modelli.valuta(scheda, pc)
                print(f"{r['repo']:60} {r['mb']:5} MB  {r['dove']:4} {r['giudizio']:6} {r['licenza']}")
        return 0
    return _acceso()


if __name__ == "__main__":
    sys.exit(main())
