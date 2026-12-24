"""Il motore: modello scelto, silenzio contro guasto, pezzi di un audio lungo. Mai un Whisper vero."""
import wave
from types import SimpleNamespace

import pytest

from pinflow import cerca, impostazioni, motore, whisper_locale


@pytest.fixture()
def scelto(tmp_path, monkeypatch):
    monkeypatch.setattr(motore, "_scelto", lambda: (tmp_path, "auto"))
    monkeypatch.setattr(motore, "_tieni", lambda s: None)
    return tmp_path


def test_senza_modello_lo_dice_e_non_si_rompe(monkeypatch):
    monkeypatch.setattr(motore.impostazioni, "carica", lambda: {**impostazioni.predefiniti(), "modello": ""})
    assert not motore.modello_pronto() and motore.stato()["manca"] is True
    assert motore.trascrivi(b"RIFF") is None and motore.scalda()["fonte"] == "manca" and motore.prepara() == "errore"


def test_modello_scelto_ma_non_scaricato_non_vale(monkeypatch, tmp_path):
    monkeypatch.setattr(motore, "MODELLI", tmp_path)
    monkeypatch.setattr(motore.impostazioni, "carica", lambda: {**impostazioni.predefiniti(), "modello": "Systran/faster-whisper-tiny"})
    assert not motore.modello_pronto()
    monkeypatch.setattr(cerca, "scaricato", lambda repo, casa: True)
    assert motore.modello_pronto()


def test_silenzio_e_guasto_sono_diversi(scelto, monkeypatch):
    assert motore.trascrivi(b"") == ""
    monkeypatch.setattr(motore.WHISPER, "trascrivi", lambda *a, **k: "")
    assert motore.trascrivi(b"RIFF") == ""
    monkeypatch.setattr(motore.WHISPER, "trascrivi", lambda *a, **k: 1 / 0)
    assert motore.trascrivi(b"RIFF") is None


def _wav(percorso, secondi, buco_s):
    import numpy as np
    x = (np.sin(np.arange(secondi * 16000) * 0.2) * 8000).astype("int16")
    x[int(buco_s * 16000):int((buco_s + 0.4) * 16000)] = 0
    with wave.open(str(percorso), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(x.tobytes())


class _Finto:
    def __init__(self):
        self.lunghezze = []

    def transcribe(self, audio, **k):
        self.lunghezze.append(len(audio) / 16000)
        parole = [SimpleNamespace(start=0.0, end=1.0, word=" Ciao"), SimpleNamespace(start=3.0, end=3.5, word=" mondo")]
        return iter([SimpleNamespace(start=0.0, end=3.5, text=" Ciao mondo", words=parole, no_speech_prob=0.0, avg_logprob=0.0, compression_ratio=1.0)]), None


def test_un_audio_lungo_si_taglia_nel_silenzio_e_ogni_pausa_fa_una_riga(tmp_path, monkeypatch):
    f, m, finto = tmp_path / "a.wav", whisper_locale.Motore(), _Finto()
    _wav(f, 150, 115.0)
    monkeypatch.setattr(m, "_carica", lambda *a: finto)
    primo = m.pezzo(f, 0.0, tmp_path)
    assert not primo["finito"] and 115.0 <= primo["fine_s"] <= 115.4  # nel buco, non a 120 s in mezzo a una parola
    assert [(r["i"], r["t"]) for r in primo["segmenti"]] == [(0.0, "Ciao"), (3.0, "mondo")]
    secondo = m.pezzo(f, primo["fine_s"], tmp_path)
    assert secondo["finito"] and secondo["fine_s"] == pytest.approx(150.0) and secondo["segmenti"][0]["i"] == round(primo["fine_s"], 1)
