"""Ricerca e scaricamento con un Hugging Face finto: niente rete nei test."""
import io
import json
import urllib.error

import pytest

from dettatura import cerca

SHA = "a" * 40
FILE = {"model.bin": b"M" * 5000, "config.json": b"{}", "README.md": b"ciao", "esegui.py": b"import os"}


class Finto:
    def __init__(self, file=FILE, taglia=0, **campi):
        self.file, self.taglia, self.chiesti = file, taglia, []
        self.scheda = {"sha": SHA, "siblings": [{"rfilename": n, "size": len(b)} for n, b in file.items()], "cardData": {"license": "mit"}, **campi}

    def __call__(self, richiesta, timeout=0):
        url, da = richiesta.full_url, richiesta.get_header("Range")
        self.chiesti.append((url, da))
        if "/api/models?" in url:
            dati = json.dumps([{"id": "a/whisper-uno", "downloads": 5, "tags": ["it", "en", "de"]}, {"id": "../whisper"}, {"id": "c/nllb-traduce"},
                               {"id": "b/due", "tags": ["automatic-speech-recognition", "it"]}]).encode()
        elif "/api/models/" in url:
            dati = json.dumps(self.scheda).encode()
        else:
            dati = self.file[url.rsplit("/", 1)[1]]
            if da:
                dati = dati[int(da[6:-1]):]
            if self.taglia:
                dati, self.taglia = dati[:self.taglia], 0
        r = io.BytesIO(dati)
        r.status = 206 if da else 200
        return r


def test_cerca_scarta_i_nomi_strani_e_i_traduttori():
    assert cerca.cerca("x", apri=Finto()) == [{"repo": "a/whisper-uno", "scaricamenti": 5}, {"repo": "b/due", "scaricamenti": 0}]


def test_il_nome_di_una_lingua_diventa_la_sua_etichetta():
    f = Finto()
    assert [m["repo"] for m in cerca.cerca("Italian turbo", apri=f)] == ["b/due", "a/whisper-uno"], "prima quelli fatti per quella lingua"
    assert "search=turbo&filter=ctranslate2%2Cit&" in f.chiesti[0][0]


@pytest.mark.parametrize("campi", [{"gated": "auto"}, {"sha": "main"}, {"siblings": [{"rfilename": "pytorch_model.bin", "size": 9}]}])
def test_dettagli_solo_modelli_pronti_e_aperti(campi):
    assert cerca.dettagli("a/uno", Finto(**campi)) is None


def test_scarica_solo_i_file_del_modello_alla_versione_vista(tmp_path):
    f, passi = Finto(), []
    casa = cerca.scarica("a/uno", tmp_path, lambda *p: passi.append(p), f)
    assert sorted(p.name for p in casa.iterdir()) == ["completo.json", "config.json", "model.bin"]  # mai programmi
    assert all(SHA in u for u, _ in f.chiesti if "/resolve/" in u) and passi[-1] == (5002, 5002)
    assert cerca.scaricato("a/uno", tmp_path) and not cerca.scaricato("../uno", tmp_path)


def test_scaricamento_interrotto_riprende(tmp_path):
    f = Finto(taglia=2000)
    with pytest.raises(OSError):
        cerca.scarica("a/uno", tmp_path, apri=f)
    assert not cerca.scaricato("a/uno", tmp_path)
    f2 = Finto()
    cerca.scarica("a/uno", tmp_path, apri=f2)
    assert ("bytes=2000-" in [d for _, d in f2.chiesti]) and (cerca.cartella_di("a/uno", tmp_path) / "model.bin").read_bytes() == FILE["model.bin"]


def test_nomi_con_percorsi_rifiutati(tmp_path):
    for nome in ("../x", "a/b/c", "a\\b", "", "a/.."):
        with pytest.raises(ValueError):
            cerca.cartella_di(nome, tmp_path)
    assert urllib.error  # il chiamante gestisce URLError come OSError
