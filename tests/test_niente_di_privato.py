"""Niente di privato nel repository: chiavi, indirizzi di rete di casa, cartelle personali, mail. E niente testi nei file che leggono altri programmi.

Qui stanno solo forme generiche. Se un controllo sbaglia, si corregge l'esempio nel file (nome@esempio.it, C:\\Users\\tu), non il controllo."""
import json
import re
import subprocess
from pathlib import Path

import pytest

from pinflow import segnale

CASA = Path(__file__).resolve().parents[1]
FORME = {
    "chiave": re.compile(r"gsk_[A-Za-z0-9]{30,}|sk-[A-Za-z0-9_-]{30,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,}|hf_[A-Za-z0-9]{30,}|AIza[\w-]{30,}"
                         r"|xox[abprs]-[\w-]{20,}|AKIA[0-9A-Z]{16}|\b\d{8,10}:AA[\w-]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY"),
    "rete di casa": re.compile(r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7]))\.\d{1,3}(?:\.\d{1,3})?\b"),
    "cartella personale": re.compile(r"(?:[A-Z]:[\\/]+Users|/c/Users|/home|/Users)[\\/]+(?!(?:tu|you|utente|user|me|Public|runneradmin)\b)[A-Za-z][\w.-]*", re.I),
    "mail": re.compile(r"\b[\w.+-]+@(?!(?:esempio|example)\.|users\.noreply\.github\.com)[\w-]+(?:\.[\w-]+)*\.(?:com|it|net|org|io|dev|me|eu)\b", re.I),
}


def _file() -> list[Path]:
    if not (CASA / ".git").exists():
        pytest.skip("copia senza git, per esempio uno zip")
    r = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=CASA, capture_output=True, check=True)
    return [CASA / n for n in r.stdout.decode("utf-8").split("\0") if n and (CASA / n).is_file()]


def _testo(f: Path) -> str:
    dati = f.read_bytes()
    return dati.decode("utf-16", "replace") if dati[:2] in (b"\xff\xfe", b"\xfe\xff") else dati.decode("latin-1")


def trova(testo: str) -> set[str]:
    return {nome for nome, forma in FORME.items() if forma.search(testo)}


def test_nel_repository_non_c_e_niente_di_privato():
    trovati = [(f.relative_to(CASA).as_posix(), i, nome) for f in _file() for i, riga in enumerate(_testo(f).splitlines(), 1)
               for nome in trova(riga)]
    assert trovati == []  # file, riga e tipo: mai il testo trovato


@pytest.mark.parametrize("nome, esempio", [
    ("chiave", "gsk" + "_" + "a1" * 20), ("chiave", "gh" + "p_" + "b2" * 18), ("chiave", "123456789" + ":AA" + "c" * 33), ("chiave", "-----BEGIN RSA " + "PRIVATE KEY-----"),
    ("rete di casa", "192." + "168.7.20"), ("rete di casa", "10." + "0.0.5"), ("rete di casa", "100." + "101.2.3"),
    ("cartella personale", "C:\\" + "Users\\mario\\Desktop"), ("cartella personale", "/home" + "/mario/x"), ("mail", "mario" + "@posta.it")])
def test_il_controllo_riconosce_davvero(nome, esempio):
    assert nome in trova(f"x = '{esempio}'")


@pytest.mark.parametrize("innocuo", ["http://127.0.0.1:1234/v1", "nome@esempio.it", r"C:\Users\tu\Vault", "versione 10.0.26300", "gsk_…", "@pytest.fixture"])
def test_e_non_si_lamenta_a_vuoto(innocuo):
    assert trova(innocuo) == set()


def test_il_segnale_dice_solo_se_si_detta(tmp_path):
    ora = iter((100.0, 107.0, 200.0))
    s = segnale.Segnale(tmp_path / "PinFlow" / "segnale.json", ora=lambda: next(ora))
    s.scrivi()
    letti = [json.loads(s.file.read_text(encoding="utf-8"))]
    for detta in (True, True, False, False):
        s.scrivi(detta)
        letti.append(json.loads(s.file.read_text(encoding="utf-8")))
    assert all(set(d) == {"v", "pid", "detta_adesso", "dettatura_da"} for d in letti)
    assert [(d["detta_adesso"], d["dettatura_da"]) for d in letti] == [(False, None), (True, 100.0), (True, 100.0), (False, 107.0), (False, 107.0)]
    s.chiudi()
    assert not s.file.exists()


def test_il_segnale_non_rompe_mai_la_dettatura(tmp_path):
    (tmp_path / "file").write_text("x", encoding="utf-8")
    segnale.Segnale(tmp_path / "file" / "segnale.json").scrivi(True)
