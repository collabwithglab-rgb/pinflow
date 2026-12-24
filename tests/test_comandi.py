"""menu «/» della scheda: /new dalla scheda all'app."""
from pathlib import Path

from tests.test_agente import _app

__all__ = []


def test_app_comando_dalla_scheda(tmp_path: Path):
    viste = []
    a = _app(tmp_path, lambda *x: {"ok": True}, lambda **k: {"esito": "annullato"})
    a.su_agente = viste.append
    a.fn_comando = lambda nome, cervello: {"ok": True, "testo": f"fatto {nome} {cervello}"}
    a.comando_scheda("k:new")  # scheda chiusa: niente
    assert viste == []
    a.scheda_aperta, a.cervello = True, "c"
    a.comando_scheda("k:new")
    assert [v["fase"] for v in viste] == ["pensa", "risposta"] and viste[-1]["testo"] == "fatto new c"
    assert a.scheda_aperta and a._risposta == "fatto new c" and a.gancio.modi[-1] == "scheda"
    a.fn_comando = lambda *x: {"ok": False, "errore": "Telefono non raggiungibile"}
    a.comando_scheda("k:new")
    assert viste[-1]["fase"] == "errore" and not a.scheda_aperta
    a.chiudi()
