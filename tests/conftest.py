"""Nessun test tocca i dati veri dell'utente: la cartella di PinFlow, durante la suite, è una cartella vuota."""
import os
import tempfile

_CASA = tempfile.mkdtemp(prefix="pinflow_test_")
os.environ["LOCALAPPDATA"] = _CASA  # prima di ogni import di pinflow
os.environ.pop("GROQ_API_KEY", None)
