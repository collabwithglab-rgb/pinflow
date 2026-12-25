"""L'app in inglese: ogni testo che si vede ha la sua traduzione, e le parole della persona non si toccano."""
import ast
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from pinflow import comandi_voce, correzione, domande, impostazioni, lingua, pannello, pulizia

CASA = Path(lingua.__file__).parent
UGUALI = {"PinFlow", "Instagram", "GitHub", "YouTube", "X", "Made by Peppe", "@giuseppz", "@giuseppz_", "collabwithglab-rgb",
          "giuseppz.vercel.app", "Claude", "Claude Code", "Pi", "Groq", "Whisper", "🤖 Claude Code", "Vault", "App", "Chat", "Mail", "No", "10 min",
          "GB", "English", "×", "Obsidian", "chat", "mail"}


@pytest.fixture
def inglese():
    lingua.imposta("en")


def tradotto(testo: str) -> bool:
    nudo = testo.strip()
    return nudo in UGUALI or nudo in lingua.tabella() or lingua.t(nudo) != nudo or not re.search(r"[A-Za-zàèéìòù]{3}", nudo)


def test_in_italiano_non_cambia_niente():
    assert lingua.t("Non ti sento") == "Non ti sento"
    assert lingua.mille(1180) == "1.180"


def test_frasi_intere_buchi_e_pezzi(inglese):
    assert lingua.t("Non ti sento") == "I can't hear you"
    assert lingua.t("Pi non è installato") == "Pi is not installed"
    assert lingua.t(" oggi") == " today"
    assert lingua.t("Pronta. Tieni premuto Tasto 5 e parla.") == "Ready. Hold Key 5 and speak."
    assert lingua.t("contesto 12k su 64k · compressione a 32k") == "context 12k of 64k · compacts at 32k"
    assert lingua.t("una frase qualunque") == "una frase qualunque"
    assert lingua.mille(1180) == "1,180"


def test_scelta_della_lingua(monkeypatch):
    for sistema, attesa in (("it", "it"), ("en", "en"), ("de", "en")):
        monkeypatch.setattr(lingua, "del_sistema", lambda s=sistema: s)
        assert lingua.imposta("auto") == attesa
    assert lingua.imposta("it") == "it"


def test_i_buchi_della_traduzione_esistono_anche_in_italiano():
    for it, en in lingua.tabella().items():
        numeri = lambda s: set(re.findall(r"\{t?(\d)\}", s))  # noqa: E731
        assert numeri(en) <= numeri(it), it


def test_ogni_testo_passato_a_t_e_in_tabella(inglese):
    mancano = []
    for f in CASA.glob("*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) == "t" and n.args:
                for c in ast.walk(n.args[0]):
                    if isinstance(c, ast.JoinedStr):
                        testo = "".join(p.value if isinstance(p, ast.Constant) else "7" for p in c.values)
                        if not tradotto(testo):
                            mancano.append((f.name, testo))
                    elif isinstance(c, ast.Constant) and isinstance(c.value, str) and not isinstance(n.args[0], ast.JoinedStr):
                        if " " in c.value.strip() and not tradotto(c.value):
                            mancano.append((f.name, c.value))
    assert mancano == []


class _Testi(HTMLParser):
    def __init__(self):
        super().__init__()
        self.testi, self.salta = [], False

    def handle_starttag(self, tag, attrs):
        self.salta = tag in ("style", "script", "title")
        self.testi += [v for k, v in attrs if k in ("title", "placeholder", "aria-label") and v]

    def handle_endtag(self, tag):
        self.salta = False

    def handle_data(self, dati):
        if not self.salta and dati.strip():
            self.testi.append(dati.strip())


def test_ogni_testo_della_pagina_e_in_tabella(inglese):
    h = _Testi()
    h.feed((CASA / "pannello.html").read_text(encoding="utf-8"))
    lasciati = ("gsk_…", "http://127.0.0.1:1234/v1", "C:\\Users\\tu\\Vault")
    assert [x for x in h.testi if x not in lasciati and not tradotto(x)] == []


def test_la_pagina_parte_nella_lingua_giusta(inglese):
    assert b'<html lang="en"' in pannello._nella_lingua(CASA / "pannello.html")
    js = pannello._nella_lingua(CASA / "lingua.js").decode()
    assert js.startswith('const LINGUA="en",DIZ={"')
    lingua.imposta("it")
    assert b'<html lang="it"' in pannello._nella_lingua(CASA / "pannello.html")
    assert pannello._nella_lingua(CASA / "lingua.js").decode().startswith('const LINGUA="it",DIZ={};')


def test_primo_avvio_su_un_pc_inglese(monkeypatch):
    monkeypatch.setattr(lingua, "del_sistema", lambda: "en")
    base = impostazioni.predefiniti()
    assert (base["lingua"], base["lingua_app"]) == ("en", "auto")
    assert "Zira" in base["voce_nome"]
    assert impostazioni.normalizza({"lingua_app": "klingon"})["lingua_app"] == "auto"


def test_pulizia_in_inglese():
    assert pulizia.pulisci("um, so I I think that that works, uh", lingua="en") == "So I I think that that works,"
    assert pulizia.pulisci("eu tenho um carro", lingua="pt") == "Eu tenho um carro"


@pytest.mark.parametrize("detta, testo, invio", [("see you there, press enter", "see you there", True), ("ok and hit return.", "ok", True),
                                                ("press enter to continue", "press enter to continue", False)])
def test_invio_a_voce_in_inglese(detta, testo, invio):
    assert comandi_voce.estrai_invio(detta) == (testo, invio)


@pytest.mark.parametrize("detta, attesa", [("What time is it.", "What time is it?"), ("Can you check the log.", "Can you check the log?"),
                                           ("When I arrive, call me.", "When I arrive, call me."), ("What a day.", "What a day."),
                                           ("Come here.", "Come here."), ("It works, right.", "It works, right?")])
def test_domande_in_inglese(detta, attesa):
    assert domande.metti_punti(detta, "en") == attesa


def test_domande_nelle_altre_lingue_restano_come_whisper():
    assert domande.metti_punti("Wer ist da.", "de") == "Wer ist da."


def test_la_correzione_parla_la_lingua_dettata():
    en = correzione._messaggi("hello", (), "chat", "en")[0]["content"]
    assert "in English" in en and "chat message" in en
    assert "testo italiano" in correzione._messaggi("ciao", (), "chat", "it")[0]["content"]


def test_tabella_valida():
    assert all(isinstance(v, str) and v for v in json.loads((CASA / "en.json").read_text(encoding="utf-8")).values())
