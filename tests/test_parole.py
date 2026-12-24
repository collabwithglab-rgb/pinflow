"""statistiche di parole e correzioni (solo conteggi, mai frasi)."""
from pathlib import Path

from pinflow import impostazioni, parole


def test_tokenizza_apostrofi_e_minuscole():
    assert parole.tokenizza("L'acqua, dell'orto: CIAO!") == ["l", "acqua", "dell", "orto", "ciao"]


def test_registra_parole_conteggi_stopword_e_profilo(tmp_path: Path):
    f = tmp_path / "parole.json"
    assert parole.registra_parole("Cioè il progetto è tipo il progetto nuovo", f, oggi="2026-11-16") == 8
    parole.registra_parole("progetto cioè", f, oggi="2026-11-17")
    p = parole.profilo(f, tmp_path / "s.json")
    assert p["totale_parole"] == 10
    assert p["top_parole"][0] == {"parola": "progetto", "n": 3}
    assert all(x["parola"] not in parole.STOPWORD for x in p["top_parole"])
    assert {"parola": "cioè", "n": 2} in p["riempitivi"]
    assert p["parole_distinte"] == 6 and p["varieta"] == 0.6
    assert "il progetto è tipo" not in f.read_text(encoding="utf-8")


def test_limite_5000_distinte_e_90_giorni(tmp_path: Path):
    f = tmp_path / "parole.json"
    parole.registra_parole(" ".join(f"w{i}x" for i in range(5100)), f, oggi="2026-01-01")
    parole.registra_parole("w1x w1x", f, oggi="2026-11-16")
    d = parole.carica(f)
    assert len(d["parole"]) == parole.MAX_DISTINTE
    assert d["parole"]["w1x"] == 3
    assert list(d["giorni"]) == ["2026-11-16"]


def test_correzioni_solo_parole_cambiate(tmp_path: Path):
    f = tmp_path / "parole.json"
    assert parole.registra_correzione("ho parlato con Gianni oggi", "ho parlato con Giovanni oggi", f, oggi="2026-11-16") == 1
    parole.registra_correzione("scrivo gianni subito", "scrivo giovanni subito", f, oggi="2026-11-17")
    assert parole.registra_correzione("a b c d e f", "x y z w v u", f) == 0
    c = parole.profilo(f, tmp_path / "s.json")["correzioni"]
    assert c == [{"prima": "gianni", "dopo": "giovanni", "n": 2, "ultima": "2026-11-17"}]
    assert "ho parlato" not in f.read_text(encoding="utf-8")


def test_file_corrotto_e_impostazione_booleana(tmp_path: Path):
    f = tmp_path / "parole.json"
    f.write_text("{non json", encoding="utf-8")
    assert parole.registra_parole("ciao ciao", f) == 2
    assert impostazioni.normalizza({})["statistiche_parole"] is False
    assert impostazioni.normalizza({"statistiche_parole": True})["statistiche_parole"] is True
    assert impostazioni.normalizza({"statistiche_parole": "no"})["statistiche_parole"] is False
