"""W7 (parole imparate) e W9 (taglio dei silenzi) della dettatura PC."""
import array
import io
import json
import math
import wave

from pinflow import app_lavoro, impara, silenzi


def _wav(blocchi: list[tuple[float, bool]], hz: int = 16000) -> bytes:
    a = array.array("h")
    for sec, voce in blocchi:
        n = int(sec * hz)
        a.extend(int(8000 * math.sin(i * 0.3)) if voce else int(20 * math.sin(i * 1.1)) for i in range(n))
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(hz)
        w.writeframes(a.tobytes())
    return b.getvalue()


def _durata(wav: bytes) -> float:
    with wave.open(io.BytesIO(wav)) as w:
        return w.getnframes() / w.getframerate()


def test_taglia_riduce_silenzio_lungo_e_tiene_la_voce():
    orig = _wav([(0.5, True), (3.0, False), (0.5, True)])
    nuovo = silenzi.taglia(orig)
    assert _durata(orig) - _durata(nuovo) > 2.0
    assert _durata(nuovo) >= 1.0 + silenzi.RESTA_S * 0.8  # la voce intera più una pausa naturale


def test_taglia_non_tocca_pause_brevi_formati_strani_e_rumore():
    corto = _wav([(0.5, True), (0.4, False), (0.5, True)])
    assert silenzi.taglia(corto) == corto
    assert silenzi.taglia(b"wav") == b"wav"
    assert silenzi.taglia(b"") == b""
    muto = _wav([(4.0, False)])
    assert silenzi.taglia(muto) == muto


def test_interruttore_spento_di_default():
    orig = _wav([(0.5, True), (3.0, False), (0.5, True)])
    assert app_lavoro.senza_silenzi(orig, {}) == orig
    assert app_lavoro.senza_silenzi(orig, {"taglia_silenzi": True}) != orig


def test_da_annulla_propone_non_toccare_senza_parole_banali():
    p = impara.da_annulla("Ci vediamo da Alessia alle cinque", "Ci vediamo da Alessia alle 5")
    assert [x["dico"] for x in p] == ["cinque"] and p[0]["tipo"] == "non_toccare"
    assert impara.da_annulla("che cosa", "che altro") == [] or all(len(x["dico"]) >= 3 for x in impara.da_annulla("che cosa", "che altro"))
    assert impara.da_annulla("una frase lunga che cambia tutta intera davvero", "tutt altra cosa del tutto diversa qui ora") == []


def test_da_modifica_solo_parole_brevi():
    p = impara.da_modifica("vado da Gianpiero domani", "vado da Giampiero domani")
    assert [(x["dico"], x["scrivi"]) for x in p] == [("Gianpiero", "Giampiero")]
    assert impara.da_modifica("uguale testo", "Uguale testo.") == []


def test_ciclo_proposta_accetta_rifiuta_e_file_senza_frasi(tmp_path):
    f = tmp_path / "prop.json"
    nuove = impara.da_modifica("vado da Gianpiero domani", "vado da Giampiero domani") + impara.da_annulla("alle cinque", "alle 5")
    assert impara.aggiungi(nuove, (), f) == 2
    assert impara.aggiungi(impara.da_annulla("alle cinque", "alle 5"), (), f) == 0  # ripetuta: sale solo n
    grezzo = f.read_text(encoding="utf-8")
    assert "vado" not in grezzo and "domani" not in grezzo  # solo coppie di parole
    el = impara.elenco(f)
    assert [p["n"] for p in el][0] == 2
    sost = next(p for p in el if p["tipo"] == "sostituisci")
    diz = impara.accetta(sost["id"], [{"dico": "x", "scrivi": ""}], f)
    assert diz[-1] == {"dico": "Gianpiero", "scrivi": "Giampiero"} and len(diz) == 2
    nt = next(p for p in impara.elenco(f))
    assert impara.rifiuta(nt["id"], f) and impara.elenco(f) == []
    assert impara.aggiungi(impara.da_annulla("alle cinque", "alle 5"), (), f) == 0  # rifiutata: non torna
    assert impara.accetta("n|boh|", (), f) is None
    json.loads(f.read_text(encoding="utf-8"))


def test_proposta_gia_nel_dizionario_non_compare(tmp_path):
    f = tmp_path / "p.json"
    diz = [{"dico": "cinque", "scrivi": ""}]
    assert impara.aggiungi(impara.da_annulla("alle cinque", "alle 5"), diz, f) == 0
