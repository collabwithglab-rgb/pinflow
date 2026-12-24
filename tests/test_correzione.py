"""PC V5 — correzione LLM, audio su Groq sotto sforzo, privacy del Privato. Nessuna rete vera."""
import collections
import io
import json
import struct
import threading
import wave
from pathlib import Path

from pinflow import app_lavoro, chiave, correzione, impostazioni, nuvola, sforzo

ORIG = "ciao come stai oggi tutto bene"
BUONO = "Ciao, come stai oggi? Tutto bene."
DIZ = [{"dico": "Kubernetes", "scrivi": ""}]


def _risposta(obj):
    return io.BytesIO(json.dumps(obj).encode())


def _opener(locale: bool, corretto: str, chiamate: list):
    def apri(req, timeout=0):
        chiamate.append(req.full_url)
        if req.full_url.endswith("/models"):
            if locale:
                return _risposta({"data": []})
            raise OSError("spento")
        corpo = json.loads(req.data.decode())
        assert corpo["temperature"] == 0 and "Kubernetes" in corpo["messages"][0]["content"]
        return _risposta({"choices": [{"message": {"content": corretto}}]})
    return apri


def _env(tmp_path: Path) -> Path:
    f = tmp_path / ".env"
    assert chiave.salva_groq("gsk_finta", f)
    return f


def test_chiave_da_env_e_assente(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert chiave.chiave_groq(_env(tmp_path)) == "gsk_finta"
    assert chiave.chiave_groq(tmp_path / "manca") == ""


def test_correzione_groq_con_coppia(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    url: list = []
    testo, coppia = correzione.correggi(ORIG, DIZ, file_env=_env(tmp_path), opener=_opener(False, BUONO, url))
    assert testo == BUONO and coppia == (ORIG, BUONO) and url[-1] == chiave.GROQ_CHAT


def test_correzione_locale_se_risponde(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    url: list = []
    testo, coppia = correzione.correggi(ORIG, DIZ, file_env=tmp_path / "manca", opener=_opener(True, BUONO, url))
    assert coppia and url[-1].startswith("http://127.0.0.1:1234/v1")


def test_correzione_groq_prima_anche_con_locale_acceso(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    url: list = []
    testo, coppia = correzione.correggi(ORIG, DIZ, file_env=_env(tmp_path), opener=_opener(True, BUONO + chr(10), url))
    assert url == [chiave.GROQ_CHAT] and testo == BUONO and coppia == (ORIG, BUONO)  # niente a capo, locale mai interrogato


def test_correzione_groq_rotto_ripiega_sul_locale(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    url: list = []
    base = _opener(True, BUONO, url)

    def apri(req, timeout=0):
        if req.full_url == chiave.GROQ_CHAT:
            url.append(req.full_url)
            raise TimeoutError("lento")
        return base(req, timeout)
    testo, coppia = correzione.correggi(ORIG, DIZ, file_env=_env(tmp_path), opener=apri)
    assert testo == BUONO and url[0] == chiave.GROQ_CHAT and url[-1].startswith("http://127.0.0.1:1234/v1")


def test_correzione_privato_mai_groq(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    url: list = []
    testo, coppia = correzione.correggi(ORIG, DIZ, privato=True, file_env=_env(tmp_path), opener=_opener(False, BUONO, url))
    assert coppia is None and testo == ORIG and url == ["http://127.0.0.1:1234/v1" + "/models"]


def test_correzione_protezioni(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    for cattivo in ("", "ok", ORIG + " " + ORIG, "Certo! Ecco il testo che hai chiesto di scrivere ora"):
        assert correzione.correggi(ORIG, DIZ, file_env=_env(tmp_path), opener=_opener(False, cattivo, [])) == (ORIG, None)
    corto = correzione.correggi("ciao amico", DIZ, file_env=_env(tmp_path), opener=_opener(False, "Ciao, amico.", []))
    assert corto == ("ciao amico", None)

    def rotto(req, timeout=0):
        raise TimeoutError("lento")
    assert correzione.correggi(ORIG, DIZ, file_env=_env(tmp_path), opener=rotto) == (ORIG, None)
    assert correzione.correggi(ORIG, DIZ, file_env=tmp_path / "manca", opener=_opener(False, "x", [])) == (ORIG, None)


def test_sforzo_gpu_cache_e_lentezza():
    sforzo._gpu.update(quando=-1e9, valore=0)
    sforzo._lenta.update(quando=-1e9, lenta=False)
    n = []

    def smi(cmd):
        n.append(1)
        return "85\n"
    assert sforzo.sotto_sforzo(smi, adesso=100.0) and sforzo.sotto_sforzo(smi, adesso=102.0) and len(n) == 1
    sforzo._gpu.update(quando=-1e9, valore=0)
    assert not sforzo.sotto_sforzo(lambda c: "10", adesso=200.0)
    assert not sforzo.sotto_sforzo(lambda c: (_ for _ in ()).throw(FileNotFoundError()), adesso=300.0)
    sforzo.nota_locale(4.0, 5.0, adesso=400.0)
    assert sforzo.sotto_sforzo(lambda c: "0", adesso=410.0) and not sforzo.sotto_sforzo(lambda c: "0", adesso=600.0)
    sforzo.nota_locale(4.0, 40.0, adesso=700.0)  # audio lungo: non conta
    assert not sforzo.sotto_sforzo(lambda c: "0", adesso=701.0)


def _wav() -> bytes:
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(struct.pack("<h", 0) * 16000)
    return b.getvalue()


def test_groq_audio_e_privato(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    visti = []

    def apri(req, timeout=0):
        visti.append(req)
        return _risposta({"text": " ciao dal cloud "})
    assert sforzo.durata_wav(_wav()) == 1.0
    assert sforzo.trascrivi_groq(_wav(), "it", file_env=_env(tmp_path), opener=apri) == "ciao dal cloud"
    assert b"whisper-large-v3-turbo" in visti[0].data and visti[0].full_url == chiave.GROQ_TRASCRIZIONE
    assert sforzo.trascrivi_groq(_wav(), "it", privato=True, file_env=_env(tmp_path), opener=apri) is None
    assert len(visti) == 1


class _Finta(app_lavoro.LavoroMixin):
    def __init__(self, nuv):
        self.impostazioni = {**impostazioni.predefiniti(), "statistiche_parole": False}  # mai scrivere nei dati veri
        self._nuvola, self.ultima_correzione = nuv, None
        self._lock, self.ultimo_audio, self.dettature = threading.Lock(), None, collections.deque()
        self._lock_scrivi = threading.Lock()
        self.file_statistiche, self._motore_caldo, self._motivo_cpu = None, True, ""
        self.scritto, self.agente = [], []
        self._fn_trascrivi = lambda *a: "ciao come stai oggi"
        self._fn_scrivi = lambda t, h: self.scritto.append(t) or "scritto"
        self._stato_lavoro = lambda *a, **k: None
        self._suona = lambda *a: None
        self._passa_all_agente = lambda t, lavoro: self.agente.append((t, lavoro["agente"]))  # corsia dell'agente


def test_elabora_corregge_e_privato(monkeypatch):
    chiamate = []

    class N:
        def audio(self, wav, lingua, imp, privato, lento=False):
            chiamate.append(("audio", privato, lento))

        def nota_locale(self, ms, s):
            pass

        def correggi(self, testo, imp, privato):
            chiamate.append(("correggi", privato))
            return "Ciao, come stai oggi.", (testo, "Ciao, come stai oggi.")
    monkeypatch.setattr(app_lavoro.statistiche, "registra", lambda **k: None)
    a = _Finta(N())
    a._elabora({"wav": b"x", "secondi": 1.0, "hwnd": 1})
    assert a.scritto == ["Ciao, come stai oggi."] and a.ultima_correzione == ("Ciao come stai oggi", "Ciao, come stai oggi.")
    b = _Finta(N())
    b._elabora({"wav": b"x", "secondi": 1.0, "agente": "p"})
    # modo agente: niente correzione (), solo la pulizia locale
    assert b.agente == [("Ciao come stai oggi", "p")] and ("audio", False, False) in chiamate
    assert chiamate.count(("correggi", False)) == 1 and ("correggi", True) not in chiamate
    c = _Finta(N())
    c._motivo_cpu = "piena"  # Whisper finirebbe sul processore: Groq subito
    c._elabora({"wav": b"x", "secondi": 1.0, "hwnd": 1})
    assert ("audio", False, True) in chiamate


def test_nuvola_interruttori(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    monkeypatch.setattr(sforzo, "sotto_sforzo", lambda *a, **k: True)
    monkeypatch.setattr(sforzo, "trascrivi_groq", lambda *a, **k: "dal cloud")
    n = nuvola.Nuvola()
    assert n.audio(b"x", "it", {"groq": True}, False) == "dal cloud"
    assert n.audio(b"x", "it", {"groq": False}, False) is None
    assert n.audio(b"x", "it", {"groq": True}, True) is None
    monkeypatch.setattr(sforzo, "sotto_sforzo", lambda *a, **k: False)
    assert n.audio(b"x", "it", {"groq": True}, False) is None
    assert n.audio(b"x", "it", {"groq": True}, False, lento=True) == "dal cloud"
    assert n.correggi("uno due tre", {"correzione": False}, False) == ("uno due tre", None)
    assert impostazioni.normalizza({"correzione": "si", "groq": False})["correzione"] is False
    assert impostazioni.normalizza({"groq": False})["groq"] is False
