"""La scheda «Modelli»: che PC è questo, quale Whisper conviene, ricerca su Hugging Face, scarico e prova di velocità vera."""
import json
import logging
import shutil
import threading
import time

from pinflow import cerca, hardware, impostazioni, microfono, modelli, motore
from pinflow.whisper_locale import prova

__all__ = ["ModelliVista"]

log = logging.getLogger("pinflow")
PROVA_S = 5


class ModelliVista:
    def __init__(self, app) -> None:
        self.app = app
        self.scarico: dict = {"repo": None, "fatti": 0, "totale": 0, "errore": ""}
        self.provando, self.ultima_prova = "", None
        self._lock, self._pc = threading.Lock(), (0.0, None)

    def _file_misure(self):
        return impostazioni.CARTELLA_DATI / "misure.json"

    def _misure(self) -> dict:
        try:
            d = json.loads(self._file_misure().read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _guarda(self) -> dict:
        """Il PC non cambia in un minuto: nvidia-smi non parte a ogni giro della pagina."""
        quando, pc = self._pc
        if pc is None or time.monotonic() - quando > 60:
            pc = hardware.guarda(motore.MODELLI)
            self._pc = (time.monotonic(), pc)
        return pc

    def _scaricati(self) -> list[str]:
        if not motore.MODELLI.is_dir():
            return []
        repo = [d.name.replace("--", "/", 1) for d in motore.MODELLI.iterdir() if d.is_dir() and "--" in d.name]
        return sorted(r for r in repo if cerca.scaricato(r, motore.MODELLI))

    def stato(self) -> dict:
        pc, imp, scaricati = self._guarda(), self.app.impostazioni, self._scaricati()
        consiglio = modelli.consiglia(pc, imp["lingua"], self._misure())
        noti = {m["repo"] for m in modelli.CATALOGO}
        for m in consiglio["modelli"]:
            m["scaricato"] = m["repo"] in scaricati
        return {"ok": True, "pc": pc, **consiglio, "tuoi": [r for r in scaricati if r not in noti], "in_uso": imp["modello"], "dispositivo": imp["dispositivo"],
                "scarico": dict(self.scarico), "provando": self.provando, "prova": self.ultima_prova}

    def azione(self, nome: str, dati: dict) -> dict:
        fn = {"cerca": self.cerca, "scarica": self.scarica, "usa": self.usa, "togli": self.togli, "prova": self.prova}.get(nome)
        return fn(dati) if fn else {"ok": False, "motivo": "sconosciuta"}

    def cerca(self, dati: dict) -> dict:
        parole = str(dati.get("parole") or "").strip()[:80]
        if not parole:
            return {"ok": False, "motivo": "vuota"}
        pc, misure, trovati = self._guarda(), self._misure(), []
        try:
            for m in cerca.cerca(parole):
                scheda = cerca.dettagli(m["repo"])
                if scheda and not (scheda["solo_en"] and self.app.impostazioni["lingua"] != "en"):
                    trovati.append({**modelli.valuta(scheda, pc, misure), "scaricamenti": m["scaricamenti"], "scaricato": cerca.scaricato(m["repo"], motore.MODELLI)})
        except (OSError, ValueError):
            return {"ok": False, "motivo": "rete"}
        return {"ok": True, "trovati": trovati}

    def scarica(self, dati: dict) -> dict:
        repo = str(dati.get("repo") or "")
        if not cerca.REPO.fullmatch(repo):
            return {"ok": False, "motivo": "repo"}
        with self._lock:
            if self.scarico["repo"]:
                return {"ok": False, "motivo": "occupato"}
            self.scarico = {"repo": repo, "fatti": 0, "totale": 0, "errore": ""}

        def lavora() -> None:
            errore = ""
            try:
                cerca.scarica(repo, motore.MODELLI, lambda f, t: self.scarico.update(fatti=f, totale=t))
                if not motore.modello_pronto():
                    self.app.aggiorna_impostazioni({"modello": repo})  # il primo scaricato è subito quello in uso
            except (OSError, ValueError) as e:
                log.warning("modello non scaricato: %s", type(e).__name__)
                errore = "scarico"
            self.scarico = {"repo": None, "fatti": 0, "totale": 0, "errore": errore}
        threading.Thread(target=lavora, name="pinflow-scarica", daemon=True).start()
        return {"ok": True}

    def usa(self, dati: dict) -> dict:
        repo = str(dati.get("repo") or "")
        if not cerca.REPO.fullmatch(repo) or not cerca.scaricato(repo, motore.MODELLI):
            return {"ok": False, "motivo": "manca"}
        self.app.aggiorna_impostazioni({"modello": repo})
        return {"ok": True}

    def togli(self, dati: dict) -> dict:
        """Cancella un modello scaricato; mai quello in uso, mai fuori dalla cartella dei modelli."""
        repo = str(dati.get("repo") or "")
        if not cerca.REPO.fullmatch(repo) or repo in (self.app.impostazioni["modello"], self.scarico["repo"]):
            return {"ok": False, "motivo": "in_uso"}
        casa = cerca.cartella_di(repo, motore.MODELLI).resolve()
        if casa.parent != motore.MODELLI.resolve() or not casa.is_dir():
            return {"ok": False, "motivo": "manca"}
        shutil.rmtree(casa, ignore_errors=True)
        return {"ok": not casa.exists()}

    def prova(self, dati: dict) -> dict:
        """Registra 5 secondi e misura l'attesa vera; da lì in poi il consiglio usa quel numero."""
        if motore.esterno() is not None or not motore.modello_pronto():
            return {"ok": False, "motivo": "manca"}
        with self._lock:
            if self.provando or self.app._sessione is not None:
                return {"ok": False, "motivo": "occupato"}
            self.provando = "ascolto"

        def lavora() -> None:
            try:
                fine, imp = time.monotonic() + PROVA_S, dict(self.app.impostazioni)
                audio = microfono.registra_sessione(lambda: "ascolto" if time.monotonic() < fine else "ferma", None, imp["microfono"])
                if audio["esito"] != "ok":
                    self.ultima_prova = {"errore": "muto"}
                    return
                self.provando = "misuro"
                r = prova(motore.WHISPER, audio["wav"], cerca.cartella_di(imp["modello"], motore.MODELLI), imp["lingua"], imp["dispositivo"])
                self._file_misure().write_text(json.dumps({**self._misure(), f"{imp['modello']}|{r['dove']}": r["attesa_s"]}), encoding="utf-8")
                self.ultima_prova = r
            except Exception as e:  # noqa: BLE001  la pagina dice che non è riuscita
                log.warning("prova non riuscita: %s", type(e).__name__)
                self.ultima_prova = {"errore": "motore"}
            finally:
                self.provando = ""
        threading.Thread(target=lavora, name="pinflow-prova", daemon=True).start()
        return {"ok": True}
