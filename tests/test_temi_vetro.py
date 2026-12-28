"""Temi doppi (chiaro/scuro), impostazioni separate app/barra ed effetto Apple Liquid Glass."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from pinflow import barra_vetro, impostazioni, temi

CASA = Path(temi.__file__).parent


def test_impostazioni_predefiniti_e_normalizza_aspetto():
    base = impostazioni.predefiniti()
    assert base["vetro"] is True
    assert base["palette"] == "carta"
    assert base["tema_barra"] == "app"
    assert base["palette_barra"] == "app"

    valido = impostazioni.normalizza({
        "vetro": False,
        "tema": "scuro",
        "palette": "oceano",
        "tema_barra": "chiaro",
        "palette_barra": "terracotta",
    })
    assert (valido["vetro"], valido["tema"], valido["palette"]) == (False, "scuro", "oceano")
    assert (valido["tema_barra"], valido["palette_barra"]) == ("chiaro", "terracotta")

    sporco = impostazioni.normalizza({
        "vetro": "si",
        "palette": "neon",
        "tema_barra": "boh",
        "palette_barra": "arcobaleno",
    })
    assert sporco["vetro"] is True
    assert sporco["palette"] == "carta"
    assert sporco["tema_barra"] == "app"
    assert sporco["palette_barra"] == "app"


def test_stile_barra_combinazioni_app_e_override(monkeypatch):
    monkeypatch.setattr(temi, "sistema_scuro", lambda cache_s=2.0: False)

    # Default: segue app (auto -> chiaro) e palette carta con vetro acceso
    s = temi.stile_barra({})
    assert s["vetro"] is True and s["chiaro"] is True and s["palette"] == "carta"

    # App scura + oceano, barra segue app
    s = temi.stile_barra({"tema": "scuro", "palette": "oceano", "tema_barra": "app", "palette_barra": "app"})
    assert s["chiaro"] is False and s["palette"] == "oceano" and s["testo"] == 0xFFFFFF

    # Override barra indipendente da app (app scura/oceano, barra chiara/salvia, vetro spento)
    s = temi.stile_barra({"tema": "scuro", "palette": "oceano", "tema_barra": "chiaro", "palette_barra": "salvia", "vetro": False})
    assert s["vetro"] is False and s["chiaro"] is True and s["palette"] == "salvia"
    assert s["testo"] == temi.PALETTE["salvia"]["chiaro"]["barra"]["testo"]

    # Sistema scuro con tema app auto, ma barra forzata chiara
    monkeypatch.setattr(temi, "sistema_scuro", lambda cache_s=2.0: True)
    assert temi.app_scuro({"tema": "auto"}) is True
    assert temi.stile_barra({"tema": "auto", "tema_barra": "chiaro"})["chiaro"] is True
    assert temi.stile_barra({"tema": "auto", "tema_barra": "app"})["chiaro"] is False


def test_sincronia_css_e_python_bg():
    css = (CASA / "pannello.css").read_text(encoding="utf-8")

    def estrai_bg(selettore: str) -> str:
        m = re.search(re.escape(selettore) + r"\{[^}]*--bg:(#[0-9a-fA-F]{6})", css)
        assert m is not None, f"manca --bg per {selettore}"
        return m.group(1).lower()

    for pal in temi.PALETTE_VALIDE:
        sel_l = ":root" if pal == "carta" else f':root[data-palette="{pal}"]'
        sel_d = ":root.dark" if pal == "carta" else f':root[data-palette="{pal}"].dark'
        assert estrai_bg(sel_l) == temi.PALETTE[pal]["chiaro"]["bg"].lower()
        assert estrai_bg(sel_d) == temi.PALETTE[pal]["scuro"]["bg"].lower()
        assert temi.sfondo_app({"palette": pal, "tema": "chiaro"}) == temi.PALETTE[pal]["chiaro"]["bg"]
        assert temi.sfondo_app({"palette": pal, "tema": "scuro"}) == temi.PALETTE[pal]["scuro"]["bg"]


def test_sfoca_pattern_sintetico_e_limiti():
    # Quadrato netto bianco su blu: dopo la sfocatura ci sono valori intermedi, alfa sempre 255
    img = np.zeros((64, 64, 4), dtype=np.uint8)
    img[..., 0] = 220
    img[..., 3] = 128
    img[16:48, 16:48, :3] = 255
    out = barra_vetro.sfoca(img)
    assert out.dtype == np.uint8 and out.ndim == 3 and out.shape[2] == 4
    assert out.flags["C_CONTIGUOUS"]
    assert (out[..., 3] == 255).all()
    assert out.shape[:2] == (16, 16)
    assert 10 < int(out[4, 8, 2]) < 245  # bordo sfumato tra blu e bianco

    # Dimensioni minime non falliscono
    piccola = np.full((3, 5, 4), 100, dtype=np.uint8)
    out_p = barra_vetro.sfoca(piccola)
    assert out_p.shape == (3, 5, 4) and (out_p[..., 3] == 255).all()

    vuota = np.zeros((0, 0, 4), dtype=np.uint8)
    assert barra_vetro.sfoca(vuota).shape == (1, 1, 4)


def test_controlli_html_e_sintassi_js():
    html = (CASA / "pannello.html").read_text(encoding="utf-8")
    for ident in ("vetro", "tema", "palette", "tema_barra", "palette_barra"):
        assert f'id="{ident}"' in html
    for pal in temi.PALETTE_VALIDE:
        assert f'value="{pal}"' in html
    js = CASA / "pannello.js"
    node = shutil.which("node")
    if node:
        r = subprocess.run([node, "--check", str(js)], capture_output=True, text=True, check=False)
        assert r.returncode == 0, r.stderr


@pytest.mark.skipif(sys.platform != "win32", reason="GDI+ c'è solo su Windows")
def test_disegno_vetro_e_opaco_chiaro_scuro(monkeypatch):
    from pinflow import barra_disegno as bd
    from pinflow import barra_logica as bl
    from pinflow import testo_dw
    from pinflow.barra_scheda_disegno import misure_scheda

    stati = ("ascolto", "bloccato", "pensa", "scheda", "chiamata", "fallita", "scritto")
    dati = {
        "domanda": "Riassumi questo punto",
        "testo": "Ecco il **riassunto** con `codice` pronto.",
        "piede": {"conv": 28, "token": 1400, "modello": "Locale", "toks": 40},
    }
    usato_dw = []
    orig_svuota = testo_dw._svuota

    def spia_svuota(gr):
        if testo_dw._s.code.get(testo_dw._k(gr)):
            usato_dw.append(True)
        return orig_svuota(gr)

    monkeypatch.setattr(testo_dw, "_svuota", spia_svuota)

    for vetro in (True, False):
        for tema in ("chiaro", "scuro"):
            stile = temi.stile_barra({"vetro": vetro, "tema": tema, "palette": "oceano"})
            usato_dw.clear()
            for stato in stati:
                alta = stato == "scheda"
                tela = bd.Tela(bd.LARGHEZZA_TELA, 320 if alta else bd.ALTEZZA_TELA)
                tela.cy = 250 if alta else bd.CY_TELA
                m = bl.Modello(bd.misura_testo)
                m.misure = misure_scheda()
                m.imposta(stato, "Cerco" if stato == "pensa" else "", "", "p", 0, dati if alta else None)
                for i in range(80 if alta else 60):
                    f = m.passo(0.016, i * 16.0, 0.08, 12.0)
                bd.disegna(tela, f, 1.0, stile=stile)
                tela.chiudi()
            if vetro:
                assert not usato_dw, f"DirectWrite ClearType non deve girare con vetro=True ({tema})"
            else:
                assert usato_dw, f"DirectWrite ClearType dovrebbe girare a riposo con vetro=False ({tema})"
