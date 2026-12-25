"""`pinflow` apre l'app. In più, senza finestre: `consiglia`, `cerca <parole>`, `mcp`, `voci` (installa Kokoro), `installa`, `disinstalla`."""
import argparse
import subprocess
import sys
from pathlib import Path

from pinflow import cerca, hardware, impostazioni, lingua, modelli, motore
from pinflow.lingua import t

__all__ = ["main"]


def _consiglia(lingua: str) -> int:
    pc = hardware.guarda(motore.MODELLI)
    scheda = pc["scheda"]
    video = f"{scheda['nome']} {scheda['mb'] / 1024:.0f} GB" if scheda else t("nessuna scheda NVIDIA")
    print(f"{pc['sistema']} · {t(str(pc['fili']) + ' fili')} · {pc['ram_mb'] / 1024:.0f} GB RAM · {video}")
    esito = modelli.consiglia(pc, lingua)
    for m in esito["modelli"]:
        attesa = f"~{m['attesa_s']} s" if m["attesa_s"] else t("da provare")
        print(f"{'->' if m['id'] == esito['scelto'] else '  '} {m['id']:18} {m['mb']:5} MB  {m['dove']:4} {attesa:>8}  {t(m['giudizio'])}")
    return 0


def _cerca(parole: str) -> int:
    pc = hardware.guarda(motore.MODELLI)
    for m in cerca.cerca(parole or "whisper"):
        if scheda := cerca.dettagli(m["repo"]):
            r = modelli.valuta(scheda, pc)
            print(f"{r['repo']:60} {r['mb']:5} MB  {r['dove']:4} {t(r['giudizio']):6} {r['licenza']}")
    return 0


def _voci() -> int:
    """Kokoro in un ambiente suo: porta con sé PyTorch, che non deve pesare sull'app."""
    from pinflow.voce_kokoro import PYTHON_VOCI
    casa = PYTHON_VOCI.parent.parent
    print(t(f"Installo la voce locale in {casa}: sono circa 3 GB."))
    if not PYTHON_VOCI.is_file():
        subprocess.run([sys.executable, "-m", "venv", str(casa)], check=True)
    subprocess.run([str(PYTHON_VOCI), "-m", "pip", "install", "kokoro>=0.9", "misaki[en]>=0.9"], check=True)
    prepara = ("from kokoro import KPipeline; p = KPipeline(lang_code='i', repo_id='hexgrad/Kokoro-82M'); "
               "[p.load_voice(v) for v in ('if_sara', 'im_nicola', 'af_heart', 'am_michael')]")
    subprocess.run([str(PYTHON_VOCI), "-c", prepara], check=True)
    print(t("Fatto. Scegli la voce in Impostazioni > Agente."))
    return 0


def main(argomenti=None) -> int:
    for uscita in (sys.stdout, sys.stderr):
        if uscita is not None and hasattr(uscita, "reconfigure"):
            uscita.reconfigure(encoding="utf-8", errors="replace")
    lingua.imposta(impostazioni.carica()["lingua_app"])
    a = argparse.ArgumentParser(prog="pinflow")
    a.add_argument("cosa", nargs="?", choices=("avvia", "consiglia", "cerca", "mcp", "voci", "installa", "disinstalla"), default="avvia")
    a.add_argument("parole", nargs="*")
    a.add_argument("--lingua", choices=impostazioni.LINGUE_VALIDE, default=None)
    v = a.parse_args(argomenti)
    if v.cosa == "consiglia":
        return _consiglia(v.lingua or impostazioni.carica()["lingua"])
    if v.cosa == "cerca":
        return _cerca(" ".join(v.parole))
    if v.cosa == "mcp":
        from pinflow import mcp
        return mcp.main()
    if v.cosa == "voci":
        return _voci()
    if sys.platform != "win32":
        print(t("Per ora PinFlow detta solo su Windows; `consiglia`, `cerca` e `mcp` funzionano ovunque."))
        return 1
    senza_finestra = Path(sys.executable).with_name("pythonw.exe")
    if v.cosa == "avvia" and sys.stdout is not None and senza_finestra.is_file():  # il terminale si può chiudere, l'app resta
        subprocess.Popen([str(senza_finestra), "-m", "pinflow"], cwd=Path(__file__).parents[1], creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
        print(t("PinFlow è acceso: lo trovi tra le icone vicino all'orologio."))
        return 0
    from pinflow import avvia
    sys.argv = ["pinflow", {"installa": "--installa", "disinstalla": "--disinstalla"}.get(v.cosa, "--apri")]
    avvia.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
