"""raccoglie i dati (frasi di 7 giorni, conteggi, poche note del vault) e scrive
il prompt per il modello locale. I numeri li calcola il codice; il modello li usa e non li inventa. Tutto resta sul PC."""
from collections import Counter

from pinflow import estensione, lingua, vault

__all__ = ["TRATTI", "conti", "messaggi", "note_vault", "scegli_frasi"]

TRATTI = ("Azione", "Curiosità", "Ordine", "Calma", "Socialità")
BUDGET_FRASI, MAX_FRASE, MAX_NOTA = 30_000, 400, 3_000  # ~9k token di frasi: un modello sul PC le legge in pochi secondi
FASCE = (("notte", 0, 6), ("mattina", 6, 12), ("pomeriggio", 12, 18), ("sera", 18, 22), ("notte", 22, 24))


def _fascia(ora: str) -> str:
    try:
        h = int(ora.split(":")[0])
    except (ValueError, IndexError):
        return "?"
    return next((n for n, a, b in FASCE if a <= h < b), "?")


def scegli_frasi(frasi: list[dict], budget: int = BUDGET_FRASI) -> list[dict]:
    """Tronca ogni frase e, se sono troppe, ne tiene un campione spalmato su tutta la settimana (non solo le ultime)."""
    corte = [{**f, "testo": f["testo"][:MAX_FRASE]} for f in frasi]
    tot = sum(len(f["testo"]) + 20 for f in corte)
    if tot <= budget or not corte:
        return corte
    n = max(1, int(len(corte) * budget / tot))
    passo = len(corte) / n
    return [corte[int(i * passo)] for i in range(n)]


def conti(frasi: list[dict], profilo: dict) -> dict:
    """Numeri veri dal codice: frasi, parole, giorni, fasce orarie, domande all'agente, riempitivi, parole più usate."""
    parole = sum(len(f["testo"].split()) for f in frasi)
    fasce = Counter(_fascia(f["ora"]) for f in frasi)
    tot_pr = max(1, int(profilo.get("totale_parole") or 0))
    return {
        "frasi": len(frasi),
        "parole": parole,
        "giorni_attivi": len({f["giorno"] for f in frasi}),
        "domande_agente": sum(1 for f in frasi if f["tipo"] == "agente"),
        "fasce_pct": {k: round(v * 100 / max(1, len(frasi))) for k, v in fasce.most_common() if k != "?"},
        "riempitivi_ogni": {r["parola"]: round(tot_pr / r["n"]) for r in (profilo.get("riempitivi") or [])[:4] if r.get("n")},
        "top_parole": [p["parola"] for p in (profilo.get("top_parole") or [])[:15]],
    }


def note_vault() -> list[tuple[str, str]]:
    """(nome, testo) di poche note su obiettivi e diario, se il vault c'è. Mancano? Si va avanti senza."""
    if tue := estensione.attiva().note_ritratto:
        return [(n, testo[:MAX_NOTA]) for n, testo in tue()]
    viste = {t["nota"]: t for parola in ("obiettivi", "goals", "diario") for t in vault.cerca(parola, 2)}
    return [(n, r["testo"][:MAX_NOTA]) for n in list(viste)[:4] if (r := vault.leggi(n))["ok"]]


SISTEMA = (
    "Sei l'osservatore personale dell'utente, una persona che detta i suoi testi. Ricevi le sue frasi "
    "dettate a voce negli ultimi 7 giorni (con giorno e ora; «agente» = domande fatte al suo assistente), numeri calcolati "
    "dal codice e alcune sue note. Scrivi il suo ritratto della settimana: simpatico ma utile, in italiano, dandogli del tu. "
    "Regole: usa solo numeri presenti nei NUMERI o contabili nelle frasi, mai inventati; collega le osservazioni ai suoi "
    "obiettivi se le note li riportano; niente diagnosi mediche o psicologiche, niente giudizi sulla persona, niente dati "
    "delicati (salute, soldi, codici); non citare frasi intere. Rispondi SOLO con un oggetto JSON: "
    '{"titolo": "2-4 parole, un soprannome simpatico", "sintesi": "una o due frasi", '
    '"osservazioni": [{"titolo": "breve", "fatto": "cosa emerge, con un numero se c\'è", "consiglio": "un\'azione concreta"}], '
    '"tratti": {"Azione": 0-100, "Curiosità": 0-100, "Ordine": 0-100, "Calma": 0-100, "Socialità": 0-100}, '
    '"temi": [{"nome": "1-3 parole", "pct": intero}]}. Da 3 a 5 osservazioni, da 3 a 5 temi con pct che sommano 100.'
)


def sistema() -> str:
    """Il prompt chiede il ritratto nella lingua dell'app; le chiavi del JSON restano italiane."""
    if lingua.corrente() == "it":
        return SISTEMA
    return SISTEMA.replace("in italiano, dandogli del tu", "in inglese, rivolgendoti direttamente alla persona") + (
        " Titolo, sintesi, osservazioni, consigli e nomi dei temi vanno scritti in inglese; le chiavi del JSON restano come sono.")


def messaggi(frasi: list[dict], numeri: dict, note: list[tuple[str, str]], precedente: dict | None) -> list[dict]:
    righe = [f"{f['giorno'][5:]} {f['ora']}{' agente' if f['tipo'] == 'agente' else ''}: {f['testo']}" for f in frasi]
    parti = ["NUMERI: " + str(numeri)]
    if precedente:
        parti.append("RITRATTO PRECEDENTE (per dire cosa è cambiato): " + str(
            {k: precedente.get(k) for k in ("data", "titolo", "tratti", "temi")}))
    parti += [f"NOTA «{n}»:\n{t}" for n, t in note]
    parti.append("FRASI:\n" + "\n".join(righe))
    return [{"role": "system", "content": sistema()}, {"role": "user", "content": "\n\n".join(parti)}]
