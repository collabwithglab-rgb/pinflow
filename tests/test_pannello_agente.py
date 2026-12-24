"""A6 (): sezione «Agente» del pannello della dettatura."""
import re
from pathlib import Path

from pinflow import impostazioni, pannello

CARTELLA = Path(pannello.__file__).parent


def test_il_pannello_serve_il_file_agente():
    assert pannello.FILE_PAGINA["/pannello_agente.js"] == "pannello_agente.js"
    html = (CARTELLA / "pannello.html").read_text(encoding="utf-8")
    assert '<script src="/pannello_agente.js"></script>' in html
    assert html.index("/pannello.js") < html.index("/pannello_agente.js")


def test_ogni_id_usato_dal_js_esiste_nella_pagina():
    html = (CARTELLA / "pannello.html").read_text(encoding="utf-8")
    js = (CARTELLA / "pannello_agente.js").read_text(encoding="utf-8")
    ids = set(re.findall(r"\$\('(ag_[a-z_]+)'\)", js)) | {f"ag_{k}" for k in "gpc"}
    assert ids >= {"ag_acceso", "ag_pred", "ag_mod", "ag_box", "ag_g", "ag_p", "ag_c"}
    for i in ids:
        assert f'id="{i}"' in html, i


def test_salvataggio_dal_pannello_resta_coerente(tmp_path: Path):
    f = tmp_path / "imp.json"
    # il pannello manda sempre tutto il blocco: togliere il predefinito lo sposta sul primo acceso
    s = impostazioni.salva({"agente": {"predefinito": "c", "attivi": ["g", "p"], "modificatore": "ctrl", "acceso": True}}, f)
    assert s["agente"] == {"predefinito": "g", "attivi": ["g", "p"], "modificatore": "ctrl", "acceso": True, "agire": False,
                           "vault": False, "mcp": False, "cartella": ""}
    vuoti = impostazioni.salva({"agente": {"attivi": [], "modificatore": "win"}}, f)
    assert vuoti["agente"]["attivi"] == ["g", "p", "c"] and vuoti["agente"]["modificatore"] == "shift"


def test_interruttore_del_pannello_vale_subito(tmp_path: Path):
    from tests.test_agente import _app, _registra_con_p

    a = _app(tmp_path, lambda *_: {"ok": True, "testo": "x"}, _registra_con_p([]))
    a.dal_pannello = True
    a._riapplica_agente()
    assert not a.agente_attivo() and a.tasto.ignora == frozenset()  # predefinito spento: P resta un tasto qualsiasi
    a.aggiorna_impostazioni({"agente": {**a.impostazioni["agente"], "acceso": True}})
    assert a.agente_attivo() and 0x50 in a.tasto.ignora
    a.aggiorna_impostazioni({"agente": {**a.impostazioni["agente"], "acceso": False}})
    assert not a.agente_attivo()
    a.chiudi()
