"""logica del fumetto (a capo, tre righe, parole che non rinascono, reset, dissolvenza, ancoraggio)."""
import pytest

from pinflow import barra_fumetto as bf


def _misura(t: str) -> float:
    return len(t) * 7.0


def _fm() -> bf.FumettoBarra:
    f = bf.FumettoBarra(_misura)
    f.passo(0.016, True)
    return f


def _vai(f: bf.FumettoBarra, s: float = 1.0, attivo: bool = True) -> dict | None:
    r = None
    for _ in range(int(s / 0.016)):
        r = f.passo(0.016, attivo)
    return r


def _parole(r: dict) -> list[tuple]:
    return [p for riga in r["righe"] for p in riga]


def test_a_capo_e_massimo_tre_righe():
    f = _fm()
    f.imposta(" ".join(["parolona"] * 10))
    r = _vai(f)
    assert len(r["righe"]) >= 2
    for riga in r["righe"]:
        larg = sum(_misura(p[0]) for p in riga) + 7.0 * (len(riga) - 1)
        assert larg <= bf.LARGO_MAX - 2 * bf.PAD_X + 1e-6
    f.imposta(" ".join(["parolalunga"] * 40))
    r = _vai(f)
    assert len(r["righe"]) == bf.MAX_RIGHE
    assert r["h"] == pytest.approx(bf.MAX_RIGHE * bf.RIGA + 2 * bf.PAD_Y, abs=0.5)
    assert r["w"] <= bf.LARGO_MAX + 0.5


def test_centrate_riga_per_riga():
    f = _fm()
    f.imposta("ciao mondo")
    r = _vai(f)
    (_, x0, _, a), (_, x1, _, _) = _parole(r)
    fine = x1 + _misura("mondo")
    assert x0 == pytest.approx(r["w"] - fine, abs=0.5)
    assert a > 0.99


def test_parole_vecchie_non_rinascono():
    f = _fm()
    f.imposta("a1 b2 c3 d4")
    _vai(f)
    f.imposta("c3 d4 e5 f6")  # la finestra scorre di due
    r = f.passo(0.016, True)
    al = {p[0]: p[3] for p in _parole(r)}
    assert al["c3"] > 0.5 and al["d4"] > 0.5
    assert al["e5"] < 0.2 and al["f6"] < 0.2  # appena nate: quasi invisibili
    r = _vai(f, 0.1)
    al = {p[0]: p[3] for p in _parole(r)}
    assert al["f6"] < al["e5"] < al["c3"]  # la seconda nuova nasce con sfasamento
    r = _vai(f, 1.0)
    assert all(p[3] > 0.5 for p in _parole(r))


def test_coda_che_cambia():
    f = _fm()
    f.imposta("uno due tre")
    _vai(f)
    f.imposta("uno due quattro")  # «tre» corretto in «quattro»: solo l'ultima rinasce
    al = {p[0]: p[3] for p in _parole(f.passo(0.016, True))}
    assert al["uno"] > 0.9 and al["due"] > 0.9 and al["quattro"] < 0.2


def test_punteggiatura_e_maiuscole_non_fanno_rinascere():
    f = _fm()
    f.imposta("alle nove poi")
    _vai(f)
    f.imposta("alle nove, Poi devo")  # Whisper rifà solo la punteggiatura: rinasce solo «devo»
    al = {p[0]: p[3] for p in _parole(f.passo(0.016, True))}
    assert al["nove,"] > 0.9 and al["Poi"] > 0.9 and al["devo"] < 0.2


def test_entrata_svelta():
    f = _fm()
    f.imposta(" ".join(f"n{i}" for i in range(bf.ULTIME_VIVE)))  # otto parole nuove insieme (tutte «vive»)
    r = _vai(f, bf.MAX_SFASATURA + bf.DURATA_NASCITA + 0.02)
    assert all(p[3] > 0.99 for p in _parole(r))  # tutte piene entro 0,35 s


def test_puntini_alfa_fisso():
    f = _fm()
    f.imposta("… alfa beta")
    r = _vai(f)
    p = _parole(r)
    assert p[0][0] == "…" and p[0][3] == pytest.approx(0.55)
    assert p[1][3] > 0.99
    assert _parole(f.passo(0.016, True))[0][3] == pytest.approx(0.55)


def test_vecchie_scolorite_ultime_piene():
    f = _fm()
    f.imposta(" ".join(f"p{i}" for i in range(1, bf.ULTIME_VIVE + 3)))
    r = _vai(f, 2.0)
    al = [p[3] for p in _parole(r)]
    assert al[0] == pytest.approx(0.55, abs=0.02) and al[1] == pytest.approx(0.55, abs=0.02)
    assert all(a > 0.98 for a in al[2:])


def test_reset_all_attivazione_e_testo_da_inattivo_ignorato():
    f = bf.FumettoBarra(_misura)
    f.imposta("fantasma")  # mai attivato: ignorato
    assert f.passo(0.016, False) is None
    f.passo(0.016, True)
    f.imposta("domanda uno")
    _vai(f)
    _vai(f, 1.0, False)
    f.imposta("tardivo")
    assert f.passo(0.016, False) is None or "tardivo" not in [p[0] for p in _parole(f.passo(0.016, False) or {"righe": []})]
    assert f.passo(0.016, True) is None  # riattivato: la vecchia domanda non c'è più
    f.imposta("domanda due")
    assert [p[0] for p in _parole(_vai(f))] == ["domanda", "due"]


def test_dissolvenza_e_none_dopo_rilascio():
    f = _fm()
    f.imposta("ciao")
    assert _vai(f)["alfa"] == pytest.approx(1.0)
    r = _vai(f, 0.1, False)
    assert 0.0 < r["alfa"] < 1.0
    assert _vai(f, 0.5, False) is None


def test_box_cresce_morbido():
    f = _fm()
    f.imposta("breve")
    w0 = _vai(f)["w"]
    f.imposta("breve " + " ".join(["lunghissimo"] * 4))
    r = f.passo(0.016, True)
    assert w0 < r["w"] < bf.LARGO_MAX and r["h"] >= bf.RIGA + 2 * bf.PAD_Y - 1e-6
    assert _vai(f, 1.5)["h"] > r["h"] - 1e-6


def test_ancoraggio():
    assert bf.ancoraggio(60.0, 38.0, -1.0) == -19.0 - bf.STACCO - 60.0
    assert bf.ancoraggio(60.0, 38.0, 1.0) == 19.0 + bf.STACCO
    top = bf.ancoraggio(bf.MAX_RIGHE * bf.RIGA + 2 * bf.PAD_Y, 38.0, -1.0)
    assert bf.ALTEZZA_FUMETTO - 65 + top > 20  # sopra la pillola il box pieno sta nella tela con spazio per l'ombra
