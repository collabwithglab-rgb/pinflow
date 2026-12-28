"""La finestra di PinFlow: sua quando si può, quella di un browser solo come ripiego. Niente finestre vere."""
import re
from pathlib import Path

import pytest

from pinflow import finestra, impostazioni, logo

URL = "http://127.0.0.1:5000/?t=abc"


@pytest.mark.skipif(finestra.sys.platform != "win32", reason="solo Windows")
def test_finestra_sua_se_c_e_pywebview(monkeypatch):
    monkeypatch.setattr(finestra.importlib.util, "find_spec", lambda nome: object())
    cmd = finestra.comando(URL)
    assert cmd[1:] == ["-m", "pinflow.finestra", f"--app={URL}"] and "edge" not in cmd[0].lower()


def test_ripiego_sul_browser(monkeypatch):
    monkeypatch.setattr(finestra.importlib.util, "find_spec", lambda nome: None)
    cmd = finestra.comando(URL)
    assert cmd[0] == str(finestra.BROWSER) and f"--app={URL}" in cmd


def test_apre_solo_la_dashboard_locale(monkeypatch):
    monkeypatch.setattr(finestra, "_apri", lambda url: pytest.fail("non doveva aprire"))
    for args in ([], ["--app=https://example.com"]):
        monkeypatch.setattr(finestra.sys, "argv", ["x", *args])
        assert finestra.main() == 2


def test_se_la_finestra_fallisce_usa_il_browser(monkeypatch):
    aperti = []
    monkeypatch.setattr(finestra, "_apri", lambda url: 1 / 0)
    monkeypatch.setattr(finestra.subprocess, "Popen", aperti.append)
    monkeypatch.setattr(finestra.sys, "argv", ["x", f"--app={URL}"])
    assert finestra.main() == 0 and aperti == [finestra.comando_browser(URL)]


def test_crediti_e_logo_nella_pagina():
    html = (Path(finestra.__file__).parent / "pannello.html").read_text(encoding="utf-8")
    assert set(re.findall(r'<a [^>]*href="(https://[^"]+)"', html)) == {
        "https://www.youtube.com/@giuseppz", "https://giuseppz.vercel.app", "https://instagram.com/giuseppz_", "https://x.com/giuseppz_", "https://github.com/collabwithglab-rgb"}
    svg = (Path(finestra.__file__).parents[1] / "docs" / "logo.svg").read_text(encoding="utf-8")
    for disegno in (logo.SEGNO, logo.SEGNO_GRIGIO):  # lo stesso segno nelle icone, nella finestra e nel README
        assert disegno.replace(" ", "") in html.replace(" ", "") and disegno.replace(" ", "") in svg.replace(" ", "")


def test_logo_ben_formato():
    quanti = {"M": 2, "L": 2, "C": 6, "Z": 0}
    for disegno in (logo.SEGNO, logo.SEGNO_GRIGIO):
        pezzi = logo.tratti(disegno)
        assert pezzi[0][0] == "M" and pezzi[-1][0] == "Z" and all(len(n) == quanti[c] for c, n in pezzi)


def test_zoom_nei_limiti():
    for dato, atteso in ((150, 150), (60, 60), (59, 100), (221, 100), (True, 100), ("90", 100), (None, 100)):
        assert impostazioni.normalizza({"zoom": dato})["zoom"] == atteso
