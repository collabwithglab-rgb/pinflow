"""della dettatura PC, voce 4: interruttore automatico di Groq (chiave.py) usato da correzione, audio e
riscrittura. Mai rete vera: urlopen finto."""
import io
import urllib.error

import pytest

from pinflow import chiave, correzione, riscrivi, sforzo


@pytest.fixture(autouse=True)
def _pulito():
    chiave.azzera_groq()
    yield
    chiave.azzera_groq()


# ---- 4. interruttore di Groq ----
class _Risp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _urlopen(esiti, viste):
    def apri(req, timeout=0):
        viste.append(req.full_url)
        e = esiti.pop(0)
        if isinstance(e, Exception):
            raise e
        return _Risp(e)
    return apri


def test_interruttore_groq_due_errori_di_rete_poi_pausa(monkeypatch):
    ora, viste = [100.0], []
    monkeypatch.setattr(chiave, "_ora", lambda: ora[0])
    esiti = [urllib.error.URLError(TimeoutError("lento")), TimeoutError("lento"), b'{"ok": 1}', b'{"ok": 2}']
    monkeypatch.setattr(chiave.urllib.request, "urlopen", _urlopen(esiti, viste))
    for _ in range(2):
        with pytest.raises(OSError):
            chiave.post_json(chiave.GROQ_CHAT, {}, 3.0, "k")
    with pytest.raises(ConnectionError):
        chiave.post_json(chiave.GROQ_CHAT, {}, 3.0, "k")  # saltato subito: nessuna attesa
    with pytest.raises(ConnectionError):
        chiave.post_multipart(chiave.GROQ_TRASCRIZIONE, {}, ("a.wav", b"x"), 20.0, "k")
    assert len(viste) == 2
    ora[0] += chiave.PAUSA_GROQ_S + 1
    assert chiave.post_json(chiave.GROQ_CHAT, {}, 3.0, "k") == {"ok": 1}  # dopo la pausa si riprova; il successo azzera
    assert chiave.groq_disponibile()
    assert chiave.post_json(chiave.GROQ_CHAT, {}, 3.0, "k") == {"ok": 2}


def test_interruttore_groq_4xx_non_conta_429_e_5xx_si(monkeypatch):
    viste = []
    monkeypatch.setattr(chiave, "_ora", lambda: 50.0)

    def http(cod):
        return urllib.error.HTTPError(chiave.GROQ_CHAT, cod, "x", {}, io.BytesIO(b"{}"))

    esiti = [http(400), http(401), http(400), http(429), http(503)]
    monkeypatch.setattr(chiave.urllib.request, "urlopen", _urlopen(esiti, viste))
    for _ in range(3):
        with pytest.raises(urllib.error.HTTPError):
            chiave.post_json(chiave.GROQ_CHAT, {}, 3.0, "k")
    assert chiave.groq_disponibile()  # richieste sbagliate: Groq c'è, l'interruttore non scatta
    for _ in range(2):
        with pytest.raises(urllib.error.HTTPError):
            chiave.post_json(chiave.GROQ_CHAT, {}, 3.0, "k")
    assert not chiave.groq_disponibile() and len(viste) == 5


def test_interruttore_non_tocca_il_locale_e_la_correzione_non_aspetta(monkeypatch, tmp_path):
    viste = []
    monkeypatch.setattr(chiave, "_ora", lambda: 10.0)
    env = tmp_path / ".env"
    assert chiave.salva_groq("gsk_k", env)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    esiti = [TimeoutError("x"), TimeoutError("x"), urllib.error.URLError(ConnectionRefusedError("spento")),
             urllib.error.URLError(ConnectionRefusedError("spento"))]
    monkeypatch.setattr(chiave.urllib.request, "urlopen", _urlopen(esiti, viste))
    testo = "questa è una frase di prova lunga"
    assert correzione.correggi(testo, file_env=env) == (testo, None)  # Groq (timeout) + controllo del locale spento
    assert correzione.correggi(testo, file_env=env) == (testo, None)
    n = len(viste)
    assert not chiave.groq_disponibile()
    monkeypatch.setattr(chiave.urllib.request, "urlopen", _urlopen([urllib.error.URLError(ConnectionRefusedError("x"))] * 3, viste))
    assert correzione.correggi(testo, file_env=env) == (testo, None)
    assert all("groq" not in u for u in viste[n:])  # Groq saltato, il locale si prova lo stesso
    assert sforzo.trascrivi_groq(b"RIFF", "it", file_env=env) is None
    assert riscrivi.riscrivi("testo", "formale", file_env=env) is None
    assert all("groq" not in u for u in viste[n:])
