"""V3: riquadro dei passi col mouse sopra la pillola «Penso» (misure finte, logica pura)."""
from pinflow import barra_passi as bp


def _misura(t: str) -> float:
    return len(t) * 6.0


def _passi(n: int = 4, domanda: str = "Quando ho l'esame di algebra?") -> bp.Passi:
    p = bp.Passi(_misura)
    p.nuovo(domanda, "g")
    for i in range(n):
        p.aggiungi(f"Passo {i}", f"dettaglio {i}" if i % 2 else "")
    return p


def test_ancora_sopra_o_sotto_la_pillola():
    assert bp.ancora_riquadro(38.0, -1.0, 100.0) == -19.0 - 10.0 - 100.0  # barra in basso: il riquadro sta sopra
    assert bp.ancora_riquadro(38.0, 1.0, 100.0) == 19.0 + 10.0  # barra in alto: sotto


def test_dissolvenza_025_e_sale_di_6_px():
    p = _passi()
    assert p.passo(0.016, False) is None  # mouse non sopra: niente
    d = p.passo(0.125, True)
    assert 0.0 < d["alfa"] < 1.0 and 0.0 < d["dy"] < 6.0
    d = p.passo(0.2, True)
    assert d["alfa"] == 1.0 and d["dy"] == 0.0
    d = p.passo(0.125, False)
    assert 0.0 < d["alfa"] < 1.0
    assert p.passo(0.2, False) is None


def test_domanda_al_massimo_due_righe_con_puntini():
    p = _passi(0, "parola " * 80)
    d = p.passo(1.0, True)
    q = [o for o in d["ops"] if o["k"] == "q"]
    assert len(q) == 2 and q[1]["t"].endswith("…") and all(_misura(o["t"]) <= 302.0 for o in q)
    assert [o["t"] for o in bp.Passi.passo(_passi(0, "Una frase breve"), 1.0, True)["ops"] if o["k"] == "q"] == ["Una frase breve"]


def test_passi_ultimi_sei_con_piu_prima_e_massimo_venti():
    p = _passi(25)
    assert len(p.passi) == bp.MAX_PASSI == 20
    ops = p.passo(1.0, True)["ops"]
    righe = [o for o in ops if o["k"] == "p"]
    assert len(righe) == 6 and [o["ora"] for o in righe] == [False] * 5 + [True]
    assert righe[-1]["nome"] == "Passo 24" and next(o for o in ops if o["k"] == "piu")["t"] == "+14 prima"
    assert not any(o["k"] == "piu" for o in _passi(6).passo(1.0, True)["ops"])


def test_il_riquadro_piu_alto_sta_nella_tela():
    p = _passi(25, "parola " * 80)
    h = p.passo(1.0, True)["h"]
    assert h + 10.0 + 19.0 + 16.0 <= bp.CY_TELA_PASSI_BASSO  # sopra la pillola (con ombra)
    assert h + 10.0 + 19.0 + 16.0 <= bp.ALTEZZA_TELA_PASSI - bp.CY_TELA_PASSI_ALTO  # o sotto
    assert bp.CY_TELA_PASSI_BASSO + 19.0 + 16.0 <= bp.ALTEZZA_TELA_PASSI


def test_secondi_footer_e_cervello():
    p = _passi(1)
    d = p.passo(1.0, True)
    assert d["tempo"] == "1 s" and p.passo(11.5, True)["tempo"] == "12 s"
    assert p.passo(0.0, True, 40.0)["tempo"] == "40 s"  # se la barra sa già i secondi
    f = next(o for o in d["ops"] if o["k"] == "f")
    assert f["sx"] == "Locale"
    p.imposta("c")
    assert next(o for o in p.passo(0.0, True)["ops"] if o["k"] == "f")["sx"] == "Claude"


def test_nulla_da_dire_nessun_riquadro_e_nuovo_azzera():
    p = bp.Passi(_misura)
    p.nuovo("", "g")
    assert p.passo(1.0, True) is None
    p = _passi(3)
    p.nuovo("altra", "g")
    assert p.passi == [] and p.passo(1.0, True)["h"] < 100.0
