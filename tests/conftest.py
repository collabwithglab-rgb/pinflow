"""Nessun test tocca i dati veri dell'utente: la cartella di PinFlow, durante la suite, è una cartella vuota."""
import os
import tempfile

import pytest

_CASA = tempfile.mkdtemp(prefix="pinflow_test_")
os.environ["LOCALAPPDATA"] = _CASA  # prima di ogni import di pinflow
os.environ.pop("GROQ_API_KEY", None)


@pytest.fixture(autouse=True)
def _pc_italiano(monkeypatch):
    """I testi attesi sono quelli del codice, in italiano, su qualunque computer giri la suite."""
    from pinflow import lingua

    monkeypatch.setattr(lingua, "del_sistema", lambda: "it")
    lingua.imposta("it")
    yield
    lingua.imposta("it")
