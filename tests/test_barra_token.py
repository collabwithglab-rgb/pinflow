"""V7: pannellino dei token dentro la scheda (misure finte, logica pura)."""
from datetime import datetime

from pinflow import barra_scheda as bs
from pinflow import barra_token as bt


def _misura(t: str, stile: str = "") -> float:
    return len(t) * 6.0


DET = {"inizio": "2026-11-16T13:02:00+00:00", "messaggi": 18, "compressioni": 0, "letti": 41200, "cache": 12300, "scritti": 3400,
       "soglia": 64000, "usati": 15360, "limite_oggi": 20}
PIEDE = {"conv": 24, "token": 142, "modello": "Gemini 3.5 Flash", "oggi": 9, "dettagli": DET}
ADESSO = datetime(2026, 11, 16, 18, 0)


def _testi(p: dict) -> str:
    return " | ".join(" ".join(str(v) for k, v in o.items() if k in ("t", "etichetta", "valore")) for o in p["ops"])


def test_numeri_all_italiana_e_orario():
    assert bt.mil(15360) == "15.360" and bt.mil(7) == "7"
    assert bt.orario("2026-11-16T14:05:00", ADESSO) == "alle 14:05"
    assert bt.orario("2026-11-15T14:05:00", ADESSO).startswith("il 15/11 alle")
    assert bt.orario("boh", ADESSO) == "" and bt.orario(None, ADESSO) == ""


def test_pannello_completo_con_tutti_i_dati():
    p = bt.costruisci(PIEDE, _misura, 400.0, ADESSO)
    t = _testi(p)
    for atteso in ("Conversazione", "Iniziata alle ", "18 messaggi", "0 compressioni", "15.360 / 64.000", "41.200 letti · 3.400 scritti",
                   "Riusati dalla cache", "23% · 12.300 token", "Gemini 3.5 Flash", "9 di ~20", "mancano ~29.400 token"):
        assert atteso in t, atteso
    assert p["w"] == 420.0 and p["h"] <= 400.0
    ctx = next(o for o in p["ops"] if o["k"] == "ctx")
    assert abs(ctx["frazione"] - 15360 / 64000) < 1e-9


def test_righe_assenti_se_manca_il_dato_e_niente_inventato():
    p = bt.costruisci({"conv": 30, "dettagli": {"messaggi": 1}}, _misura, 400.0, ADESSO)
    t = _testi(p)
    assert "1 messaggio" in t and "messaggi" not in t.replace("1 messaggio", "")
    assert "cache" not in t and "Modello" not in t and "oggi" not in t and "compressioni" not in t and "Iniziata" not in t
    assert "30%" in t and "/nuovo" not in t  # solo la percentuale: nessun token inventato
    solo = bt.costruisci({"conv": 30}, _misura, 400.0)  # 🤖 senza dettagli: il contesto del piè di pagina basta
    assert solo is not None and any(o.get("valore") == "30%" for o in solo["ops"])
    assert bt.costruisci({}, _misura, 400.0) is None  # niente da dire: niente pannello
    assert bt.costruisci(None, _misura, 400.0) is None and bt.costruisci({"dettagli": {}}, _misura, 400.0) is None


def test_avviso_e_colori_oltre_il_70():
    p = bt.costruisci({"dettagli": {"usati": 50000, "soglia": 64000}}, _misura, 400.0)
    assert "Conviene /nuovo: la conversazione è al 78%" in _testi(p)


def test_se_non_c_e_spazio_perde_le_righe_meno_importanti_ma_resta_dentro():
    pieno = bt.costruisci(PIEDE, _misura, 400.0, ADESSO)
    stretto = bt.costruisci(PIEDE, _misura, 110.0, ADESSO)
    assert stretto["h"] <= 110.0 < pieno["h"]
    nomi = [o["k"] for o in stretto["ops"]]
    assert nomi[0] == "titolo" and "ctx" in nomi and nomi.count("riga") < 5
    una = bt.costruisci(PIEDE, _misura, 40.0, ADESSO)  # nemmeno titolo + barra: una riga sola
    assert [o["k"] for o in una["ops"]] == ["ctx1"] and una["h"] <= 40.0 and "15.360 / 64.000" in _testi(una)
    assert bt.costruisci(PIEDE, _misura, 20.0, ADESSO) is None


def test_scheda_corta_il_pannello_non_sale_sulla_testata():
    s = bs.Scheda({"testo": "a\nb\nc", "domanda": "d", "piede": PIEDE}, _misura)
    assert s.pannello is not None and s.y_piede - 8.0 - s.pannello["h"] >= s.y_risposta - 4.0 - 1e-9


def test_valore_lungo_si_taglia_e_resta_a_destra():
    det = dict(DET, messaggi=1)
    p = bt.costruisci({"modello": "x" * 90, "dettagli": det}, _misura, 400.0, ADESSO)
    riga = next(o for o in p["ops"] if o["k"] == "riga" and o["etichetta"] == "Modello")
    assert riga["valore"].endswith("…") and riga["x"] + _misura(riga["valore"]) <= 392.0 + 1e-6


def test_scheda_hover_clic_e_apertura_animata():
    s = bs.Scheda({"testo": "a\nb\nc\nd\ne", "piede": PIEDE}, _misura)
    assert s.pannello is not None and s.tk.rett is not None
    w, h = bs.LARGO, s.h
    x = -w / 2.0 + bs.PAD + 10.0
    y = -h / 2.0 + s.y_piede + 8.0
    t = s.t_piede + 3.0
    assert s.elemento(x, y, w, h, True) == "tk" and s.tk.sopra  # manina e «sopra»
    assert s.elemento(x, y, w, h, False) == "" and not s.tk.sopra  # piè di pagina non ancora visibile
    s.mouse(x, y, w, h, True)
    for i in range(30):
        f = s.passo(t + i * 0.016)
    assert f["tk"] == 1.0
    # il mouse esce dalla scheda: si chiude, ma non di colpo
    s.mouse(900.0, 900.0, w, h, True)
    assert not s.tk.sopra and not s.fermo(t + 5.0)  # sta ancora chiudendosi: la barra deve ridisegnare
    for i in range(30):
        f = s.passo(t + 1.0 + i * 0.016)
    assert f["tk"] == 0.0 and s.fermo(t + 5.0)


def test_clic_tiene_aperto_secondo_clic_chiude():
    s = bs.Scheda({"testo": "a\nb\nc\nd\ne", "piede": PIEDE}, _misura)
    w, h = bs.LARGO, s.h
    x, y = -w / 2.0 + bs.PAD + 10.0, -h / 2.0 + s.y_piede + 8.0
    s.mouse(x, y, w, h, True)
    s.tocca_token()
    assert s.tk.fisso
    s.mouse(900.0, 900.0, w, h, True)  # mouse via: resta aperto
    assert s.tk.bersaglio() == 1.0
    s.mouse(x, y, w, h, True)
    s.tocca_token()  # secondo clic: chiuso anche se il mouse è ancora sopra
    assert not s.tk.fisso and s.tk.bersaglio() == 0.0
    s.mouse(x + 1.0, y, w, h, True)
    assert s.tk.bersaglio() == 0.0  # finché non esce e rientra
    s.mouse(900.0, 900.0, w, h, True)
    s.mouse(x, y, w, h, True)
    assert s.tk.bersaglio() == 1.0


def test_pannello_resta_aperto_col_mouse_sul_pannello_e_sta_dentro_la_scheda():
    s = bs.Scheda({"testo": "a\nb\nc\nd\ne", "piede": PIEDE}, _misura)
    w, h = bs.LARGO, s.h
    x, y = -w / 2.0 + bs.PAD + 10.0, -h / 2.0 + s.y_piede + 8.0
    s.mouse(x, y, w, h, True)
    xr, yr, wr, hr = s.tk.rett_pannello(w)
    assert xr >= 10.0 and xr + wr <= w - 10.0 and yr >= s.y_risposta - 4.0 - 1e-9  # margini 10 px, mai sporgente
    s.mouse(0.0, -h / 2.0 + yr + hr / 2.0, w, h, True)  # dal pulsante al pannello
    assert s.tk.sopra


def test_senza_dettagli_nessun_comportamento_nuovo():
    s = bs.Scheda({"testo": "ciao", "piede": {"conv": 20}}, _misura)
    assert s.pannello is None
    w, h = bs.LARGO, s.h
    assert s.elemento(-w / 2.0 + bs.PAD + 10.0, -h / 2.0 + s.y_piede + 8.0, w, h, True) == ""
    assert s.passo(5.0)["tk"] == 0.0 and s.fermo(s.t_piede + 5.0)


def test_risposta_cortissima_senza_spazio_niente_pannello():
    assert bs.Scheda({"testo": "ciao", "piede": PIEDE}, _misura).pannello is None


def test_contesto_diverso_dalla_soglia_di_compressione():
    """CTX-PC: 💻 con finestra 65536 e compressione a 32000 ➜ testo con entrambe le cifre, barra sulla soglia."""
    p = bt.costruisci({"dettagli": {"usati": 12300, "soglia": 32000, "contesto": 65536}}, _misura, 400.0)
    assert "contesto 12k su 64k · compressione a 32k" in _testi(p)
    assert abs(next(o for o in p["ops"] if o["k"] == "ctx")["frazione"] - 12300 / 32000) < 1e-9
