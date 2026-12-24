"""PC W10 — riscrivi: modello (Groq poi locale), controlli sull'uscita, passi del cursore per
l'annulla, chip «Riscrivi» nella barra. Nessuna chiamata di rete vera."""
import io
import json
from pathlib import Path

from pinflow import comandi_voce, riscrivi
from pinflow.barra_agente import CHIP_RISCRIVI, GLIFI, NOMI, VistaAgente


def test_passi_cursore():
    assert comandi_voce.passi_cursore("abc ") == 4 and comandi_voce.passi_cursore("caffè") == 5
    assert comandi_voce.passi_cursore("a\r\nb") == 0 and comandi_voce.passi_cursore("café") == 0
    assert comandi_voce.passi_cursore("") == 0


# ---- Barra ----
def test_chip_riscrivi_riusa_la_pillola_dell_agente():
    assert NOMI[CHIP_RISCRIVI] == "Riscrivi" and GLIFI[CHIP_RISCRIVI] == ""
    visti = []
    v = VistaAgente(lambda *x: visti.append(x))
    v.su_stato("bloccato")
    v.su_agente({"fase": "agente", "cervello": CHIP_RISCRIVI})
    v.su_stato("attesa")
    v.su_stato("scritto")
    assert visti[1][:4] == ("agente", "bloccato", "", CHIP_RISCRIVI) and visti[2][0] == "pensa" and visti[3][0] == "scritto"


# ---- Modello ----
class _Risposta(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _opener(groq=None, locale=None, vivo=True, chiamate=None):
    def apri(req, timeout=0):
        url = req.full_url
        (chiamate if chiamate is not None else []).append((url, json.loads(req.data) if req.data else None, timeout))
        if url.endswith("/models"):
            if not vivo:
                raise OSError("spento")
            return _Risposta(b"{}")
        testo = groq if "groq" in url else locale
        if isinstance(testo, Exception):
            raise testo
        return _Risposta(json.dumps({"choices": [{"message": {"content": testo}}]}).encode())
    return apri


def test_riscrivi_prima_groq_poi_locale(monkeypatch, tmp_path: Path):
    env = tmp_path / ".env"
    monkeypatch.setenv("GROQ_API_KEY", "chiave-finta")
    chiamate = []
    assert riscrivi.riscrivi("ciao", "formale", env, _opener(groq="Buongiorno", chiamate=chiamate)) == "Buongiorno"
    corpo = chiamate[0][1]
    assert corpo["model"] == "openai/gpt-oss-120b" and corpo["reasoning_effort"] == "low" and chiamate[0][2] == 8.0
    assert "«««ciao»»»" in corpo["messages"][1]["content"] and "formale" in corpo["messages"][1]["content"]
    assert riscrivi.riscrivi("ciao", "formale", env, _opener(groq=OSError("429"), locale="Salve")) == "Salve"
    assert riscrivi.riscrivi("ciao", "formale", env, _opener(groq="", locale="Salve")) == "Salve"  # vuota: scartata
    assert riscrivi.riscrivi("ciao", "formale", env, _opener(groq=OSError("x"), vivo=False)) is None
    monkeypatch.delenv("GROQ_API_KEY")
    chiamate = []
    assert riscrivi.riscrivi("ciao", "formale", env, _opener(locale="Salve", chiamate=chiamate)) == "Salve"
    assert not any("groq" in c[0] for c in chiamate)  # senza chiave solo il locale
    assert riscrivi.riscrivi("", "formale", env, _opener(locale="x")) is None
    assert riscrivi.riscrivi("x" * (riscrivi.MAX_TESTO + 1), "formale", env, _opener(locale="x")) is None


def test_controlli_sull_uscita():
    p = riscrivi.pulisci_uscita
    assert p('"Buongiorno a tutti"', "ciao a tutti") == "Buongiorno a tutti"
    assert p("«Salve»", "ciao") == "Salve"
    assert p('"Ciao", disse "Marco"', "ciao disse marco") == '"Ciao", disse "Marco"'  # virgolette interne: restano
    assert p('"citazione"', '"citazione vecchia"') == '"citazione"'  # c'erano già nel testo
    assert p("```\nriga 1\nriga 2\n```", "a\nb") == "riga 1\nriga 2"
    assert p("«««Testo»»»", "testo") == "Testo"
    assert p("<think>ragiono</think>\nFatto", "fatto") == "Fatto"
    assert p("   ", "ciao") is None and p("", "ciao") is None
    assert p("a" * 601, "ciao") is None and p("a" * 600, "ciao") == "a" * 600
    assert p("Riga uno\n\nRiga due", "x") == "Riga uno\n\nRiga due"  # gli a capo restano
