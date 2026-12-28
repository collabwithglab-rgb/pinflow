"""gestione atomica di impostazioni.json senza dipendenze Windows."""
import copy
import json
import os
import secrets
from pathlib import Path

from pinflow import lingua
from pinflow.temi import INTENSITA_BASE, INTENSITA_MAX, INTENSITA_MIN, PALETTE_BARRA_VALIDE, PALETTE_VALIDE, TEMI_BARRA_VALIDI

__all__ = [
    "CARTELLA_DATI",
    "FILE_IMPOSTAZIONI",
    "MODI_VALIDI",
    "PALETTE_BARRA_VALIDE",
    "PALETTE_VALIDE",
    "POSIZIONI_VALIDE",
    "STILI_VALIDI",
    "TEMI_BARRA_VALIDI",
    "TIENI_PRONTO_VALIDI",
    "carica",
    "grandezze",
    "normalizza",
    "parole_calde",
    "predefiniti",
    "salva",
]

CARTELLA_DATI = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PinFlow"
FILE_IMPOSTAZIONI = CARTELLA_DATI / "impostazioni.json"

MODI_VALIDI = ("tenuto", "tocco", "entrambi")
TIENI_PRONTO_VALIDI = (10, 60, "sempre")
POSIZIONI_VALIDE = ("basso", "alto")
GRANDEZZA_MIN, GRANDEZZA_MAX = 70, 200  # % di barra e risposta, per i monitor 2K e per il 1080p; 0 = automatica
RIGHE_1080 = 1200  # fino a qui un monitor conta come 1080p
ZOOM_MIN, ZOOM_MAX = 60, 220
LINGUE_VALIDE = ("it", "en", "es", "fr", "de", "pt")
STILI_VALIDI = ("chat", "mail", "appunti", "codice")  # «appunti» = la correzione di sempre, «codice» = nessuna correzione AI

_PREDEFINITI: dict = {
    "acceso": True,
    "chiamate": False,  # la domanda quando parte una chiamata; spenta: registrare gli altri ha regole diverse da Paese a Paese
    "chiamate_mai": [],  # le app per cui non chiederla più, per nome
    "tasto": [0xA2, 0xA4],  # VK_LCONTROL + VK_LMENU (Ctrl+Alt sinistro)
    "tasto_cerca": [0xA2, 0xA0, 0xDC],  # Ctrl+Shift+\
    "tasto_ultima": [0xA2, 0xA4, 0x56],  # Ctrl+Alt+V reincolla l'ultima dettatura
    "tasto_annulla_ai": [0xA2, 0xA4, 0x5A],  # Ctrl+Alt+Z annulla la correzione AI (testo grezzo)
    "modo": "entrambi",
    "microfono": -1,
    "lingua": "it",  # quella in cui si detta; al primo avvio quella di Windows
    "lingua_app": "auto",  # i testi dell'app: it, en, o quella di Windows
    "pulizia": True,
    "correzione": False,  # LLM (Groq se c'è la chiave, altrimenti il motore locale) sistema il testo stile Wispr Flow; mai in modo agente
    "groq": False,  # sotto sforzo (o Whisper locale su CPU/freddo) l'audio va a Groq Whisper
    "solo_pc": False,  # «Tutto sul PC»: niente servizi online, qualunque cosa dicano le altre voci (uscite.py)
    "aggiunta": False,  # l'ultima volta c'era un'aggiunta personale: se sparisce, l'app si ferma (estensione.py)
    "audio_privato": False,  # True = anche la voce delle domande riservate può andare a Groq
    "groq_testo": True,  # con la chiave, correzione e riscrittura usano Groq; False = solo il motore locale
    "a_pezzi": True,  # trascrive alle pause mentre parli, al rilascio resta solo la coda
    "taglia_silenzi": False,  # taglio dei silenzi prima di Whisper, letto in app_lavoro.py
    "voce_risposta": False,  # la risposta dell'agente letta ad alta voce (voce di Windows, locale); spenta di default
    "voce_motore": "windows",  # letta solo per i vecchi `voce_nome` senza «motore:» (compatibilità)
    "voce_nome": "windows:Microsoft Elsa Desktop",  # voce principale «motore:nome»
    "voce_riserva": "kokoro:im_nicola",  # voce di riserva se la principale non parte (Nicola, sul PC, se installata)
    "voce_privato": "",  # chi legge le risposte dei cervelli riservati; vuota = la voce principale
    "invio_a_voce": True,  # «premi invio» a voce a fine frase
    "snippet": [],  # [{"dico": frase breve, "testo": testo lungo}]; scatta solo se la dettatura è la frase da sola
    "stili_app": True,  # stile della correzione scelto dall'app in cui scrivi (STILI_VALIDI)
    "stili_per_app": {},  # scelte dell'utente {"whatsapp.exe": "chat"}; vincono sulla scelta automatica
    "riscrivi": False,  # Ctrl+Alt poi R = il testo selezionato viene riscritto come dici a voce
    "tieni_pronto": 60,
    "posizione": "basso",
    "dimensione": 0,  # % della barra sui monitor 2K e oltre; 0 = la trova da sola
    "dimensione_1080": 0,  # e su quelli fino a 1200 righe (pixel più grossi)
    "risposta": 0,  # lo stesso per il pannello di risposta
    "risposta_1080": 0,
    "suoni": True,
    "avvio": False,
    "statistiche_parole": False,  # conteggi di parole e correzioni, solo locali
    "tema": "auto",
    "palette": "carta",
    "vetro": True,
    "vetro_intensita": INTENSITA_BASE,  # %: 0 quasi pieno, 100 molto trasparente
    "leggera": False,  # PC meno potenti: niente sfocatura dal vivo, meno fotogrammi e animazioni
    "tema_barra": "app",
    "palette_barra": "app",
    "zoom": 100,  # % della finestra: Ctrl e +, −, 0
    # dettatura → agente: g motore locale, p Pi, c Claude Code; frecce col modificatore scelto
    "agente": {"predefinito": "g", "attivi": ["g", "p", "c"], "modificatore": "shift", "acceso": False,
               "agire": False,  # True = Pi e Claude Code possono anche cambiare file
               "vault": False,  # True = anche Pi e Claude Code leggono il vault (le note escono dal PC)
               "mcp": False,  # gli altri programmi possono fare domande a voce e usare Whisper (collegamento.py)
               "cartella": ""},  # dove lavorano Pi e Claude Code; vuota = la cartella personale
    "locale_url": "http://127.0.0.1:1234/v1",  # llama.cpp, LM Studio, Ollama (:11434/v1): qualsiasi server compatibile OpenAI
    "locale_modello": "",  # vuoto = quello che il server ha acceso
    "vault": "",  # cartella del vault Obsidian (o di note Markdown); vuota = nessuno
    "nome": "",  # come salutarti nella finestra
    "modello": "",  # il modello Whisper scelto; vuoto = si parte dal consiglio
    "dispositivo": "auto",
    "dizionario": [],
}


def predefiniti() -> dict:
    """Restituisce una copia fresca delle impostazioni predefinite."""
    base = copy.deepcopy(_PREDEFINITI)
    if (sistema := lingua.del_sistema()) != "it":
        base.update(lingua=sistema, voce_nome="windows:Microsoft Zira Desktop", voce_riserva="kokoro:am_michael")
    return base


def _normalizza_tasti(valore, fallback: list[int]) -> list[int]:
    if not isinstance(valore, list) or not valore:
        return list(fallback)
    out: list[int] = []
    for v in valore[:4]:
        if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 0xFE and v != 0xA5:
            if v not in out:
                out.append(v)
    return out or list(fallback)


def _normalizza_dizionario(valore) -> list[dict[str, str]]:
    if not isinstance(valore, list):
        return copy.deepcopy(_PREDEFINITI["dizionario"])
    out: list[dict[str, str]] = []
    visti: set[str] = set()
    for voce in valore[:200]:
        if not isinstance(voce, dict):
            continue
        dico = str(voce.get("dico") or "").strip()
        scrivi = str(voce.get("scrivi") or "").strip()
        if not dico or "\n" in dico or "\r" in dico:
            continue
        chiave = dico.lower()
        if chiave in visti:
            continue
        visti.add(chiave)
        out.append({"dico": dico, "scrivi": scrivi})
    return out


def _normalizza_snippet(valore) -> list[dict[str, str]]:
    """W3: al massimo 50 voci; frase su una riga (≤ 60 caratteri), testo con i suoi a capo (≤ 4000)."""
    if not isinstance(valore, list):
        return []
    out: list[dict[str, str]] = []
    visti: set[str] = set()
    for voce in valore[:50]:
        if not isinstance(voce, dict):
            continue
        dico = " ".join(str(voce.get("dico") or "").split())[:60]
        testo = str(voce.get("testo") or "").replace("\r\n", "\n").replace("\r", "\n").strip("\n")[:4000]
        if not dico or not testo.strip() or dico.lower() in visti:
            continue
        visti.add(dico.lower())
        out.append({"dico": dico, "testo": testo})
    return out


def _normalizza_stili(valore) -> dict[str, str]:
    """W6: {nome del programma in minuscolo: stile}, al massimo 60 programmi."""
    if not isinstance(valore, dict):
        return {}
    out: dict[str, str] = {}
    for app, stile in list(valore.items())[:60]:
        nome = str(app).strip().lower()[:60]
        if nome and stile in STILI_VALIDI:
            out[nome] = stile
    return out


def _normalizza_mai(valore) -> list[str]:
    if not isinstance(valore, list):
        return []
    out: list[str] = []
    for nome in valore[:30]:
        pulito = nome.strip()[:40] if isinstance(nome, str) else ""
        if pulito and pulito.lower() not in (x.lower() for x in out):
            out.append(pulito)
    return out


def grandezze(imp: dict, righe: int, scala: float = 1.0) -> tuple[float, float]:
    """(barra, pannello di risposta) per un monitor alto `righe` pixel con lo zoom di Windows `scala`; 1,0 = 100%.

    In automatico più grande dove una lettera ha pochi pixel: è lì che la scrittura sembra sgranata."""
    piccolo = righe <= RIGHE_1080
    auto = 110 if scala >= 1.5 else 115 if scala >= 1.25 else 130 if piccolo else 120
    coda = "_1080" if piccolo else ""
    return (imp.get("dimensione" + coda) or auto) / 100.0, (imp.get("risposta" + coda) or auto) / 100.0


def normalizza(dati: dict | None) -> dict:
    """Valida e completa un dizionario di impostazioni coi valori predefiniti."""
    base = predefiniti()
    if not isinstance(dati, dict):
        return base
    if isinstance(dati.get("acceso"), bool):
        base["acceso"] = dati["acceso"]
    if isinstance(dati.get("chiamate"), bool):
        base["chiamate"] = dati["chiamate"]
    base["chiamate_mai"] = _normalizza_mai(dati.get("chiamate_mai"))
    base["tasto"] = _normalizza_tasti(dati.get("tasto"), _PREDEFINITI["tasto"])
    base["tasto_cerca"] = _normalizza_tasti(dati.get("tasto_cerca"), _PREDEFINITI["tasto_cerca"])
    for chiave_tasto in ("tasto_ultima", "tasto_annulla_ai"):
        base[chiave_tasto] = _normalizza_tasti(dati.get(chiave_tasto), _PREDEFINITI[chiave_tasto])
    if dati.get("modo") in MODI_VALIDI:
        base["modo"] = dati["modo"]
    mic = dati.get("microfono")
    if isinstance(mic, int) and not isinstance(mic, bool) and mic >= -1:
        base["microfono"] = mic
    elif isinstance(mic, str) and mic.strip():
        base["microfono"] = mic.strip()
    if dati.get("lingua_app") in lingua.DISPONIBILI:
        base["lingua_app"] = dati["lingua_app"]
    if dati.get("lingua") in LINGUE_VALIDE:
        base["lingua"] = dati["lingua"]
    for chiave_bool in ("pulizia", "correzione", "groq", "a_pezzi", "invio_a_voce", "voce_risposta", "taglia_silenzi",
                        "stili_app", "riscrivi", "solo_pc", "audio_privato", "groq_testo", "aggiunta", "vetro", "leggera"):
        if isinstance(dati.get(chiave_bool), bool):
            base[chiave_bool] = dati[chiave_bool]
    base["snippet"] = _normalizza_snippet(dati.get("snippet"))
    base["stili_per_app"] = _normalizza_stili(dati.get("stili_per_app"))
    if dati.get("voce_motore") in ("windows",):
        base["voce_motore"] = dati["voce_motore"]
    for chiave_voce in ("voce_nome", "voce_riserva"):
        if isinstance(dati.get(chiave_voce), str) and dati[chiave_voce].strip():
            base[chiave_voce] = " ".join(dati[chiave_voce].split())[:80]
    base["voce_privato"] = _riga(dati.get("voce_privato"), 80)
    tp = dati.get("tieni_pronto")
    if tp in TIENI_PRONTO_VALIDI and not isinstance(tp, bool):
        base["tieni_pronto"] = tp
    elif str(tp) in ("10", "60"):
        base["tieni_pronto"] = int(tp)
    for chiave in ("dimensione", "dimensione_1080", "risposta", "risposta_1080"):
        n = dati.get(chiave)
        if isinstance(n, int) and not isinstance(n, bool) and GRANDEZZA_MIN <= n <= GRANDEZZA_MAX:
            base[chiave] = n
        if "risposta" not in dati and n == 115:  # file di prima: 115 era il valore di fabbrica, non una scelta
            base[chiave] = 0
    zoom = dati.get("zoom")
    if isinstance(zoom, int) and not isinstance(zoom, bool) and ZOOM_MIN <= zoom <= ZOOM_MAX:
        base["zoom"] = zoom
    if dati.get("posizione") in POSIZIONI_VALIDE:
        base["posizione"] = dati["posizione"]
    if isinstance(dati.get("suoni"), bool):
        base["suoni"] = dati["suoni"]
    if isinstance(dati.get("avvio"), bool):
        base["avvio"] = dati["avvio"]
    if isinstance(dati.get("statistiche_parole"), bool):
        base["statistiche_parole"] = dati["statistiche_parole"]
    intensita = dati.get("vetro_intensita")
    if isinstance(intensita, int) and not isinstance(intensita, bool) and INTENSITA_MIN <= intensita <= INTENSITA_MAX:
        base["vetro_intensita"] = intensita
    if dati.get("tema") in ("auto", "chiaro", "scuro"):
        base["tema"] = dati["tema"]
    if dati.get("palette") in PALETTE_VALIDE:
        base["palette"] = dati["palette"]
    if dati.get("tema_barra") in TEMI_BARRA_VALIDI:
        base["tema_barra"] = dati["tema_barra"]
    if dati.get("palette_barra") in PALETTE_BARRA_VALIDE:
        base["palette_barra"] = dati["palette_barra"]
    if "dizionario" in dati:
        base["dizionario"] = _normalizza_dizionario(dati.get("dizionario"))
    base["agente"] = _normalizza_agente(dati.get("agente"))
    for chiave, massimo in (("nome", 40), ("modello", 120), ("locale_modello", 120), ("vault", 300)):
        base[chiave] = _riga(dati.get(chiave), massimo)
    url = _riga(dati.get("locale_url"), 200).rstrip("/")
    if url.startswith(("http://", "https://")):
        base["locale_url"] = url
    if dati.get("dispositivo") in ("auto", "cuda", "cpu"):
        base["dispositivo"] = dati["dispositivo"]
    return base


def _riga(valore, massimo: int) -> str:
    """Un testo su una riga sola, senza spazi intorno né virgolette (i percorsi copiati da Esplora file le hanno)."""
    return " ".join(valore.split()).strip('"')[:massimo] if isinstance(valore, str) else ""


def _normalizza_agente(valore) -> dict:
    """Almeno un cervello acceso, il predefinito tra gli accesi, ordine fisso g → p → c."""
    out = copy.deepcopy(_PREDEFINITI["agente"])
    if not isinstance(valore, dict):
        return out
    attivi = valore.get("attivi")
    if isinstance(attivi, list):
        scelti = [c for c in ("g", "p", "c") if c in attivi]
        if scelti:
            out["attivi"] = scelti
    out["predefinito"] = valore.get("predefinito") if valore.get("predefinito") in out["attivi"] else out["attivi"][0]
    if valore.get("modificatore") in ("shift", "ctrl", "alt"):
        out["modificatore"] = valore["modificatore"]
    for chiave in ("acceso", "agire", "vault", "mcp"):
        out[chiave] = valore.get(chiave) is True
    out["cartella"] = _riga(valore.get("cartella"), 300)
    return out


def carica(percorso: Path | None = None) -> dict:
    """Carica le impostazioni da disco; se il file manca o è corrotto restituisce i predefiniti."""
    f = percorso or FILE_IMPOSTAZIONI
    try:
        grezzo = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return predefiniti()
    return normalizza(grezzo)


def salva(dati: dict, percorso: Path | None = None) -> dict:
    """Salva atomicamente le impostazioni normalizzate e le restituisce."""
    f = percorso or FILE_IMPOSTAZIONI
    pulito = normalizza(dati)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f"{f.name}.{secrets.token_hex(4)}.tmp")
    try:
        tmp.write_text(json.dumps(pulito, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(f)
    finally:
        tmp.unlink(missing_ok=True)
    return pulito


def parole_calde(imp: dict) -> list[str]:
    """Estrae le parole da passare come hotwords a Whisper (dico e scrivi)."""
    out: list[str] = []
    for voce in imp.get("dizionario") or ():
        if not isinstance(voce, dict):
            continue
        # Solo parole vere: «la mia mail → nome@esempio.it» è una sostituzione, Whisper non deve sentire la mail
        bersaglio = str(voce.get("scrivi") or voce.get("dico") or "").strip()
        if bersaglio and " " not in bersaglio and "@" not in bersaglio and "/" not in bersaglio and bersaglio not in out:
            out.append(bersaglio)
    return out[:60]
