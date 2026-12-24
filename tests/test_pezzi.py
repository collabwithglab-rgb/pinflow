"""trascrizione a pezzi: tagli alle pause, coda al rilascio, ripiego su tutto l'audio. Nessun Whisper vero."""
import io
import math
import struct
import threading
import wave

from pinflow import pezzi

BLOCCO = 800  # campioni = 50 ms


def _blocco(ampiezza: float) -> bytes:
    return struct.pack(f"<{BLOCCO}h", *(int(ampiezza * 32767 * math.sin(i / 3)) for i in range(BLOCCO)))


VOCE, ZITTO = _blocco(0.1), _blocco(0.0005)


def _secondi(wav: bytes) -> float:
    with wave.open(io.BytesIO(wav)) as w:
        return round(w.getnframes() / 16000, 1)


def _nutri(p: pezzi.Pezzi, *tratti: tuple[bytes, float]) -> None:
    for blocco, secondi in tratti:
        for _ in range(round(secondi * 20)):
            p.aggiungi(blocco)


def test_taglia_alla_pausa_e_al_rilascio_resta_la_coda():
    visti = []

    def trascrivi(wav):
        visti.append(_secondi(wav))
        return f"pezzo{len(visti)}"
    p = pezzi.Pezzi(trascrivi)
    _nutri(p, (VOCE, 3.0), (ZITTO, 0.5), (VOCE, 4.0), (ZITTO, 0.5), (VOCE, 2.0))
    assert p.n_pezzi == 1  # la prima pausa arriva prima dei 6 s: nessun taglio
    assert p.chiudi(5) == "pezzo1 pezzo2"
    assert visti[0] == 7.7 and visti[1] == 2.3  # pausa rilevata dopo 0,4 s, taglio 0,2 s indietro


def test_nessun_taglio_o_coda_muta():
    p = pezzi.Pezzi(lambda wav: "x")
    _nutri(p, (VOCE, 4.0))
    assert p.chiudi(5) is None  # niente pezzi: il chiamante rifà tutto come prima
    chiamate = []
    q = pezzi.Pezzi(lambda wav: chiamate.append(1) or "solo")
    _nutri(q, (VOCE, 7.0), (ZITTO, 1.5))
    assert q.chiudi(5) == "solo" and len(chiamate) == 1  # coda fatta solo di silenzio: niente Whisper (allucinazioni)


def test_pezzo_guasto_o_coda_guasta_rifanno_tutto():
    n = []

    def guasto_al_primo(wav):
        n.append(1)
        return None if len(n) == 1 else "ok"
    p = pezzi.Pezzi(guasto_al_primo)
    _nutri(p, (VOCE, 7.0), (ZITTO, 0.5), (VOCE, 2.0))
    assert p.chiudi(5) is None
    q = pezzi.Pezzi(lambda wav: None if _secondi(wav) < 5 else "ok")
    _nutri(q, (VOCE, 7.0), (ZITTO, 0.5), (VOCE, 2.0))
    assert q.chiudi(5) is None


def test_senza_pause_taglia_al_tetto_e_testo_fatto_in_ordine():
    sblocca = threading.Event()

    def lento(wav):
        sblocca.wait(5)
        return f"{_secondi(wav)}s"
    p = pezzi.Pezzi(lento)
    _nutri(p, (VOCE, 26.0))
    assert p.n_pezzi == 1 and p.testo_fatto() == ""  # ancora in lavorazione
    assert len(p.coda_pcm()) <= 1 * pezzi.BYTE_SEC
    sblocca.set()
    assert p.chiudi(5).startswith("25.0s ")
    assert p.testo_fatto() == "25.0s"


def test_scarta_ferma_tutto():
    chiamate = []
    p = pezzi.Pezzi(lambda wav: chiamate.append(1) or "x")
    p.scarta()
    _nutri(p, (VOCE, 7.0), (ZITTO, 0.5))
    assert p.n_pezzi == 0 and chiamate == []
