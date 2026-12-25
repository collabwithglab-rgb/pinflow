"""pannello: rotta /stili-app, pagine nuove di snippet e stili, interruttore riscrivi."""
import json
import re

from pinflow import pannello as pn
from pinflow import stile_app
from tests.test_pannello import _chiedi, _entra, aperto  # noqa: F401


def test_rotta_stili_app(aperto, monkeypatch):  # noqa: F811
    p, comandi, _ = aperto
    monkeypatch.setattr(stile_app, "finestra", lambda h: ("whatsapp.exe", "", ""))
    stile_app._viste.clear()
    stile_app.per_lavoro(1, {})
    p.app.impostazioni = {**p.app.impostazioni, "stili_per_app": {"slack.exe": "mail"}}
    assert _chiedi(p, "GET", "/stili-app")[0].status == 403  # serve la sessione
    _, h = _entra(p, comandi)
    r, d = _chiedi(p, "GET", "/stili-app", intestazioni=h)
    v = json.loads(d)
    assert r.status == 200
    assert v[0] == {"app": "whatsapp.exe", "stile": "chat", "automatico": "chat", "scelto": False}
    assert {"app": "slack.exe", "stile": "mail", "automatico": "chat", "scelto": True} in v
    stile_app._viste.clear()


def test_salvataggio_snippet_e_stili(aperto):  # noqa: F811
    p, comandi, salvate = aperto
    _, h = _entra(p, comandi)
    _chiedi(p, "POST", "/impostazioni", {"snippet": [{"dico": "ciao", "testo": "a\nb"}]}, h)
    _chiedi(p, "POST", "/impostazioni", {"stili_per_app": {"x.exe": "chat"}, "stili_app": False, "riscrivi": False}, h)
    assert salvate[-2] == {"snippet": [{"dico": "ciao", "testo": "a\nb"}]}
    assert salvate[-1]["riscrivi"] is False and salvate[-1]["stili_app"] is False


def test_pagine_nuove_servite_e_collegate(aperto):  # noqa: F811
    p, comandi, _ = aperto
    _, h = _entra(p, comandi)
    for via in ("/pannello_snippet.js", "/pannello_stili.js"):
        r, d = _chiedi(p, "GET", via, intestazioni=h)
        assert r.status == 200 and "javascript" in r.getheader("Content-Type") and d
    html = _chiedi(p, "GET", "/app", intestazioni=h)[1].decode("utf-8")
    for ident in ("sn_f", "sn_dico", "sn_testo", "sn_lista", "stili_app", "st_lista", "riscrivi"):
        assert f'id="{ident}"' in html
    for js in ("/pannello_snippet.js", "/pannello_stili.js"):
        assert f'src="{js}"' in html
    assert "Snippet vocali" in html and "Stile per app" in html and "Ctrl+Alt, poi R" in html
    assert not re.search(r"https?://(?!127\.0\.0\.1|www\.w3\.org)", re.sub(r"<a [^>]*>", "", html))


def test_i_dati_vanno_con_textcontent():
    for f in ("pannello_snippet.js", "pannello_stili.js"):
        assert "innerHTML" not in (pn.CARTELLA / f).read_text(encoding="utf-8")
