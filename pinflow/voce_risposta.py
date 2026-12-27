"""la risposta dell'agente letta ad alta voce (facoltativa, chiave `voce_risposta`).

Le voci si indicano come «motore:nome» (`kokoro:im_nicola`, `windows:<nome SAPI>`), tutte sul PC. Principale
`voce_nome`, riserva `voce_riserva`, ultimo ripiego la voce di Windows. Un `voce_nome` vecchio
senza «:» vale come voce Windows (`voce_motore` resta letta solo per quello). Ogni motore sta dietro l'interfaccia `Motore`
(voci / parla / ferma / in_corso / disponibile / chiudi); `MOTORI` è l'unico posto da toccare per aggiungerne uno.
Motore Windows: SAPI via System.Speech in PowerShell (niente rete), processo separato che si ferma uccidendolo. Le voci OneCore
(Cosimo) non sono visibili a System.Speech. Mai testi nei log.
"""
import logging
import re
import subprocess
import threading
import weakref
from collections.abc import Callable

from pinflow import estensione, lingua, uscite

__all__ = ["FRASE_PROVA", "LIMITE_CARATTERI", "LIMITE_S", "MOTORI", "Motore", "MotoreWindows", "ORDINE", "VOCE_PREDEFINITA", "VOCE_PRINCIPALE",
           "VOCE_RISERVA", "VoceRisposta", "etichetta_voce", "parla_qualcuno", "pulisci_per_voce", "spezza_voce"]

log = logging.getLogger("pinflow")

LIMITE_CARATTERI = 3500  # oltre, si legge fino all'ultima frase intera che ci sta
LIMITE_S = 300.0  # il processo non resta mai orfano oltre questo (3500 caratteri letti stanno sotto i 5 minuti)
VOCE_PREDEFINITA = "Microsoft Elsa Desktop"  # ultimo ripiego (locale, sempre presente)
VOCE_PRINCIPALE = "windows:Microsoft Elsa Desktop"  # c'è già in Windows
VOCE_RISERVA = "kokoro:im_nicola"  # più naturale, da installare con `pinflow voci`
FRASE_PROVA = "Ciao, questa è la voce che leggerà le risposte."
# stdin: prima riga = nome della voce (mai dentro il comando: niente iniezioni), il resto = testo
SCRIPT = (
    "[Console]::InputEncoding=[Text.Encoding]::UTF8;Add-Type -AssemblyName System.Speech;"
    "$r=[Console]::In;$n=$r.ReadLine();$t=$r.ReadToEnd();"
    "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
    "try{$s.SelectVoice($n)}catch{try{$s.SelectVoiceByHints('NotSet','NotSet',0,[Globalization.CultureInfo]'CULTURA')}catch{}};"
    "$s.Speak($t)"
)
SCRIPT_ELENCO = (
    "Add-Type -AssemblyName System.Speech;(New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices()|"
    "?{$_.Enabled}|%{$_.VoiceInfo.Name+'|'+$_.VoiceInfo.Culture.Name}"
)
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍←-⇿⌀-⏿■-◿]")


def pulisci_per_voce(testo: str) -> str:
    """Via markdown, emoji, link e blocchi di codice: resta solo quello che ha senso a voce."""
    t = re.sub(r"```.*?```", " ", testo or "", flags=re.S)
    t = re.sub(r"`([^`]*)`", r"\1", t)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)  # [testo](link) ➜ testo
    t = re.sub(r"https?://\S+|www\.\S+", " ", t)
    t = re.sub(r"(?m)^\s{0,3}(#{1,6}|>|[-*+➜•]|\d+[.)])\s+", "", t)
    t = re.sub(r"[*_~|#>]+", " ", t)
    t = _EMOJI.sub(" ", t)
    t = re.sub(r"\s*\n\s*", ". ", t.strip())
    t = re.sub(r"([.!?:;])\s*\.\s*", r"\1 ", t)
    t = re.sub(r"\s+", " ", t).strip(" .")
    if len(t) > LIMITE_CARATTERI:
        t = t[:LIMITE_CARATTERI]
        fine = max(t.rfind(". "), t.rfind("? "), t.rfind("! "))
        t = t[: fine + 1] if fine > LIMITE_CARATTERI // 2 else t
    return t


def _avvia(comando: list[str]) -> subprocess.Popen:
    return subprocess.Popen(comando, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _elenco_windows() -> list[str]:
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", SCRIPT_ELENCO], capture_output=True,
                           timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return []
    righe = [x.strip().split("|") for x in r.stdout.decode("utf-8", "replace").splitlines() if "|" in x]
    mie = [n for n, c in righe if c.lower()[:2] in (lingua.corrente(), lingua.del_sistema())]
    return mie or [n for n, _c in righe]


class Motore:
    """Interfaccia di un motore di sintesi: `parla` non blocca, `ferma` interrompe subito."""

    sul_pc = False  # True solo se il testo non lascia questo computer: chi non lo dice conta come online

    def voci(self) -> list[str]:
        return []

    def parla(self, testo: str, voce: str) -> bool:
        return False

    def prepara(self, voce: str) -> None:
        """Facoltativo: tiene pronto quel che serve a `parla` (non blocca, idempotente, scade da solo)."""

    def lascia(self) -> None:
        """Rinuncia a quel che `prepara` teneva pronto."""

    def ferma(self) -> None:
        pass

    def in_corso(self) -> bool:
        return False

    def disponibile(self) -> bool:
        return True

    def chiudi(self) -> None:
        self.ferma()


class MotoreWindows(Motore):
    sul_pc = True

    def __init__(self, runner: Callable[[list[str]], object] = _avvia, elenco: Callable[[], list[str]] = _elenco_windows) -> None:
        self._runner, self._elenco, self._voci = runner, elenco, None
        self._lock, self._proc = threading.Lock(), None
        self._timer: threading.Timer | None = None

    def voci(self) -> list[str]:
        if self._voci is None:  # PowerShell ci mette ~1 s: una volta sola
            self._voci = self._elenco()
        return list(self._voci)

    def parla(self, testo: str, voce: str) -> bool:
        self.ferma()
        nome = " ".join((voce or VOCE_PREDEFINITA).split())
        try:
            proc = self._runner(["powershell", "-NoProfile", "-NonInteractive", "-Command", SCRIPT.replace("CULTURA", "en-US" if lingua.corrente() == "en" else "it-IT")])
            proc.stdin.write((nome + "\n" + testo).encode("utf-8"))
            proc.stdin.close()
        except (OSError, ValueError):
            log.info("voce risposta: non partita")
            return False
        with self._lock:
            self._proc = proc
            self._timer = threading.Timer(LIMITE_S, self.ferma)
            self._timer.daemon = True
            self._timer.start()
        log.info("voce risposta: lettura avviata (%s caratteri)", len(testo))
        return True

    def in_corso(self) -> bool:
        with self._lock:
            p = self._proc
        return p is not None and p.poll() is None

    def ferma(self) -> None:
        with self._lock:
            proc, timer, self._proc, self._timer = self._proc, self._timer, None, None
        if timer is not None:
            timer.cancel()
        if proc is not None and proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass


def _kokoro() -> Motore:
    from pinflow.voce_kokoro import MotoreKokoro
    return MotoreKokoro()


MOTORI: dict[str, Callable[[], Motore]] = {"windows": MotoreWindows, "kokoro": _kokoro}
ORDINE = ("kokoro", "windows")


def _fabbriche() -> dict[str, Callable[[], Motore]]:
    """Le voci di serie più quelle di un'aggiunta personale (estensione.py), che a pari nome vince."""
    return {**MOTORI, **{k: crea for k, (crea, _) in estensione.attiva().voci.items()}}


def spezza_voce(identificatore: object, motore_vecchio: str = "windows", validi: tuple | dict | None = None) -> tuple[str, str]:
    """«motore:nome» ➜ (motore, nome). Un nome vecchio senza «:» vale come voce del `motore_vecchio` (di norma Windows)."""
    s, validi = " ".join(str(identificatore or "").split()), _fabbriche() if validi is None else validi
    motore, sep, nome = s.partition(":")
    if sep and motore in validi and nome.strip():
        return motore, nome.strip()
    return (motore_vecchio or "windows"), s


def etichetta_voce(motore: str, nome: str) -> str:
    from pinflow import voce_kokoro

    sue = estensione.attiva().voci.get(motore, (None, {}))[1]
    trovata = {**voce_kokoro.ETICHETTE, **sue}.get(f"{motore}:{nome}")
    if trovata:
        return trovata
    breve = nome.removeprefix("Microsoft ").removesuffix(" Desktop").strip() or nome
    return f"{breve} di Windows" if motore == "windows" else breve


class VoceRisposta:
    """Legge le impostazioni (`voce_nome`, `voce_riserva`, `voce_motore` solo per i nomi vecchi) a ogni lettura: il pannello
    cambia voce senza riavvio. Catena per ogni risposta: voce principale ➜ riserva ➜ Elsa di Windows; passa alla successiva
    se il motore non è disponibile o non riesce a partire (rete assente, servizio muto, venv mancante)."""

    def __init__(self, impostazioni: Callable[[], dict] = dict, motori: dict[str, Callable[[], Motore]] | None = None) -> None:
        self._imp, self._fabbriche, self._motori = impostazioni, motori or _fabbriche(), {}
        _istanze.add(self)

    def _motore(self, nome: str) -> Motore:
        nome = nome if nome in self._fabbriche else "windows"
        if nome not in self._motori:
            self._motori[nome] = self._fabbriche[nome]()
        return self._motori[nome]

    def _scelte(self) -> tuple[tuple[str, str], tuple[str, str]]:
        imp = self._imp()
        vecchio = imp.get("voce_motore") if imp.get("voce_motore") in self._fabbriche else "windows"
        principale = spezza_voce(imp.get("voce_nome") or VOCE_PRINCIPALE, vecchio)
        riserva = spezza_voce(imp.get("voce_riserva") or VOCE_RISERVA, "windows")
        return principale, riserva

    def _principale(self, riservata: bool) -> tuple[tuple[str, str], bool]:
        """(voce che parla per prima, solo voci sul PC?). Se per le risposte riservate hai scelto una voce sul PC, neanche la riserva va online."""
        imp, scelta = self._imp(), self._scelte()[0]
        solo = uscite.solo_pc(imp)
        if riservata and imp.get("voce_privato"):
            scelta = spezza_voce(imp["voce_privato"])
            solo = solo or self._sul_pc(scelta[0])
        return scelta, solo

    def _sul_pc(self, motore: str) -> bool:
        return motore in self._fabbriche and self._motore(motore).sul_pc is True

    def _catena(self, riservata: bool = False) -> list[tuple[str, str]]:
        (principale, solo), riserva = self._principale(riservata), self._scelte()[1]
        catena: list[tuple[str, str]] = []
        for voce in (principale, riserva, ("windows", VOCE_PREDEFINITA)):
            if voce not in catena:
                catena.append(voce)
        return [v for v in catena if self._sul_pc(v[0])] if solo else catena

    def _prova_catena(self, testo: str, catena: list[tuple[str, str]]) -> bool:
        self.ferma()  # mai due voci insieme, anche di motori diversi
        for motore, nome in catena:
            if motore not in self._fabbriche:
                continue
            try:
                m = self._motore(motore)
                if m.disponibile() and m.parla(testo, nome):
                    return True
            except Exception as e:  # un motore rotto non deve zittire la risposta
                log.info("voce risposta: motore %s fallito (%s)", motore, type(e).__name__)
            log.info("voce risposta: %s non disponibile, passo oltre", motore)
        return False

    def parla(self, testo: str, riservata: bool = False) -> bool:
        pulito = pulisci_per_voce(testo)
        return bool(pulito) and self._prova_catena(pulito, self._catena(riservata))

    def prepara(self, riservata: bool = False) -> None:
        """L'agente comincia a pensare: la voce principale si prepara (player avviato, connessione aperta) così la risposta
        si sente quasi insieme al testo. Non blocca; costo zero se `voce_risposta` è spenta; scade da sola se non serve."""
        if not self._imp().get("voce_risposta"):
            return
        (motore, nome), solo = self._principale(riservata)
        if motore not in self._fabbriche or (solo and not self._sul_pc(motore)):
            return
        try:
            m = self._motore(motore)
            if m.disponibile():
                m.prepara(nome)
        except Exception as e:  # mai un errore della voce dentro il flusso dell'agente
            log.info("voce risposta: preparazione %s fallita (%s)", motore, type(e).__name__)

    def lascia(self) -> None:
        """La risposta non verrà letta (errore, dettatura in corso): libera subito quel che `prepara` teneva pronto."""
        for m in self._motori.values():
            m.lascia()

    def prova(self, voce: str | None = None) -> bool:
        """Pulsante «Prova»: una frase con la voce indicata (o la principale), SENZA ripiego: si sente quella vera."""
        principale, _r = self._scelte()
        scelta = spezza_voce(voce, "windows") if voce else principale
        if uscite.solo_pc(self._imp()) and not self._sul_pc(scelta[0]):
            return False
        return self._prova_catena(lingua.t(FRASE_PROVA), [scelta])

    def elenco(self) -> dict:
        """Voci per i due menu: [{id, nome}] (solo motori disponibili) + le due scelte attuali."""
        voci = []
        for motore in (*(m for m in self._fabbriche if m not in ORDINE), *(m for m in ORDINE if m in self._fabbriche)):
            m = self._motore(motore)
            if m.disponibile():
                voci += [{"id": f"{motore}:{n}", "nome": etichetta_voce(motore, n)} for n in m.voci()]
        principale, riserva = self._scelte()
        privata = self._imp().get("voce_privato")
        usate = [principale, riserva, *([spezza_voce(privata)] if privata else [])]
        presenti = {v["id"] for v in voci}
        voci += [{"id": ":".join(s), "nome": etichetta_voce(*s) + ", da installare"} for s in dict.fromkeys(usate) if ":".join(s) not in presenti]
        return {"voci": voci, "scelta": ":".join(principale), "riserva": ":".join(riserva)}

    def in_corso(self) -> bool:
        return any(m.in_corso() for m in list(self._motori.values()))  # list: la barra chiede da un altro thread

    def ferma(self) -> None:
        for m in self._motori.values():
            m.ferma()

    def chiudi(self) -> None:
        for m in self._motori.values():
            m.chiudi()


_istanze: "weakref.WeakSet[VoceRisposta]" = weakref.WeakSet()


def parla_qualcuno() -> bool:
    """una risposta è letta ad alta voce adesso. La barra non chiude da sola la scheda a metà lettura."""
    try:
        return any(v.in_corso() for v in list(_istanze))
    except Exception:  # noqa: BLE001
        return False
