"""V4 fumetto: sopra i pezzi, ritrascrive solo l'audio non ancora pronto e solo durante la registrazione in modo agente.
parte alle pause (al più tardi dopo il passo), mai sul silenzio, non aspetta i pezzi in volo, Groq coi gettoni."""
import math
import struct
import threading
import time

from pinflow import fumetto, pezzi

VOCE = struct.pack("<800h", *(int(3276 * math.sin(i / 3)) for i in range(800)))
ZITTO = struct.pack("<800h", *([8] * 800))


def _nutri(p, blocco, secondi):
    for _ in range(round(secondi * 20)):
        p.aggiungi(blocco)


def _orologio():
    t = [0.0]
    return t, (lambda s: t.__setitem__(0, t[0] + s)), (lambda: t[0])


def _aspetta_pronti(p):
    for _ in range(200):
        if p.pronti:
            return
        time.sleep(0.01)


def test_ultime_parole():
    assert fumetto.ultime_parole("a b c", 5) == "a b c"
    assert fumetto.ultime_parole("a b c d", 2) == "… c d"
    assert fumetto.ultime_parole("") == ""


def _chiudi_pezzi(p: pezzi.Pezzi) -> None:
    p.scarta()
    if p._thread is not None:
        p._thread.join(1.0)


def test_trascrive_finche_registra_e_poi_si_ferma():
    p = pezzi.Pezzi(lambda wav: "mai")
    try:
        _nutri(p, VOCE, 1.0)
        sessione = {"stato": "ascolto", "pezzi": p}
        testi, giri = [], []
        _, dormi, ora = _orologio()

        def trascrivi(wav):
            giri.append(len(wav))
            _nutri(p, VOCE, 0.1)
            if len(giri) == 2:
                sessione["stato"] = "ferma"
            return f"parola{len(giri)}"

        f = fumetto.Fumetto(trascrivi, testi.append, dormi=dormi, ora=ora)
        f.avvia(sessione)
        f._thread.join(2)
        assert not f._thread.is_alive()
        assert testi == ["parola1"] and len(giri) == 2  # il secondo pezzo arriva a registrazione finita: non si mostra
    finally:
        _chiudi_pezzi(p)


def test_parole_dei_pezzi_piu_coda():
    p = pezzi.Pezzi(lambda wav: "gia fatto")
    try:
        _nutri(p, VOCE, 7.0)
        _nutri(p, ZITTO, 0.5)
        _nutri(p, VOCE, 1.0)
        _aspetta_pronti(p)
        sessione = {"stato": "ascolto", "pezzi": p}
        testi = []
        t, avanza, ora = _orologio()

        def trascrivi(wav):
            sessione["stato"] = "bloccato"  # resta viva: si ferma al giro dopo
            return "coda"

        def dormi(s):
            avanza(s)
            if len(testi) >= 2:
                sessione["stato"] = "ferma"

        f = fumetto.Fumetto(trascrivi, testi.append, dormi=dormi, ora=ora)
        f.avvia(sessione)
        f._thread.join(2)
        assert testi == ["gia fatto", "gia fatto coda"]  # il pezzo pronto si vede subito, senza richieste
    finally:
        _chiudi_pezzi(p)


def test_pezzo_in_volo_non_blocca_il_fumetto():
    libera = threading.Event()
    p = pezzi.Pezzi(lambda wav: (libera.wait(2), "pezzo")[1])
    try:
        _nutri(p, VOCE, 7.0)
        _nutri(p, ZITTO, 0.5)
        _nutri(p, VOCE, 1.0)
        assert p.n_pezzi == 1 and not p.pronti
        sessione = {"stato": "ascolto", "pezzi": p}
        testi, lunghi = [], []
        _, avanza, ora = _orologio()

        def trascrivi(wav):
            lunghi.append((len(wav) - 44) / fumetto.BYTE_SEC)
            sessione["stato"] = "ferma"
            return "tutto da capo"

        try:
            f = fumetto.Fumetto(trascrivi, testi.append, dormi=avanza, ora=ora)
            f.avvia(sessione)
            f._thread.join(2)
        finally:
            libera.set()
        assert lunghi == [8.5]  # pezzo in volo + coda, dall'inizio: le parole del pezzo non spariscono
        assert testi == []  # registrazione finita durante la richiesta: nulla da mostrare
        _aspetta_pronti(p)
        assert p.per_fumetto()[0] == "pezzo" and p.per_fumetto()[2] > 0
    finally:
        _chiudi_pezzi(p)


def test_silenzio_non_si_ritrascrive():
    p = pezzi.Pezzi(lambda wav: "mai")
    try:
        _nutri(p, VOCE, 1.0)
        sessione = {"stato": "ascolto", "pezzi": p}
        giri = []
        t, avanza, ora = _orologio()

        def dormi(s):
            avanza(s)
            _nutri(p, ZITTO, 0.05)
            if t[0] > 5.0:
                sessione["stato"] = "ferma"

        f = fumetto.Fumetto(lambda wav: giri.append(t[0]) or "ciao", lambda _t: None, dormi=dormi, ora=ora)
        f.avvia(sessione)
        f._thread.join(2)
        assert len(giri) == 1
    finally:
        _chiudi_pezzi(p)


def _parla_a_frasi(sforzo: bool, groq_minuto=lambda: 0, durata: float = 20.0):
    """Frasi da 1 s con pause da 0,3 s: torna gli istanti delle richieste del fumetto."""
    p = pezzi.Pezzi(lambda wav: "pezzo")
    try:
        sessione = {"stato": "ascolto", "pezzi": p}
        giri = []
        t, avanza, ora = _orologio()

        def dormi(s):
            avanza(s)
            _nutri(p, VOCE if (t[0] % 1.3) < 1.0 else ZITTO, 0.05)
            if t[0] > durata:
                sessione["stato"] = "ferma"

        f = fumetto.Fumetto(lambda wav: giri.append(t[0]) or "frase", lambda _t: None, lambda: sforzo, dormi=dormi, ora=ora,
                            groq_minuto=groq_minuto)
        f.avvia(sessione)
        f._thread.join(5)
        return giri
    finally:
        _chiudi_pezzi(p)


def test_locale_alle_pause():
    giri = _parla_a_frasi(False)
    assert len(giri) >= 14  # una richiesta per frase (ogni 1,3 s), non una al secondo a caso
    assert all(b - a >= fumetto.RIPOSO_S for a, b in zip(giri, giri[1:]))


def test_sforzo_gettoni_e_passo_minimo():
    giri = _parla_a_frasi(True)
    assert all(b - a >= fumetto.MIN_SFORZO_S - 1e-9 for a, b in zip(giri, giri[1:]))
    assert len(giri) <= fumetto.GETTONI + 20.0 / fumetto.RICARICA_S + 1  # in media una ogni 4 s
    assert len(giri) >= 5


def test_sforzo_rispetta_il_tetto_groq():
    assert _parla_a_frasi(True, groq_minuto=lambda: fumetto.LIMITE_GROQ_MIN) == []
    assert len(_parla_a_frasi(False, groq_minuto=lambda: fumetto.LIMITE_GROQ_MIN)) > 0  # in locale il tetto non conta


def test_whisper_lento_lascia_spazio_ai_pezzi():
    p = pezzi.Pezzi(lambda wav: "pezzo")
    try:
        sessione = {"stato": "ascolto", "pezzi": p}
        giri = []
        t, avanza, ora = _orologio()

        def trascrivi(wav):
            giri.append(t[0])
            avanza(7.0)  # Whisper su CPU: ~7 s a richiesta
            return "lento"

        def dormi(s):
            avanza(s)
            _nutri(p, VOCE if (t[0] % 1.3) < 1.0 else ZITTO, 0.05)
            if t[0] > 40.0:
                sessione["stato"] = "ferma"

        f = fumetto.Fumetto(trascrivi, lambda _t: None, dormi=dormi, ora=ora)
        f.avvia(sessione)
        f._thread.join(5)
        assert len(giri) >= 2 and all(b - a >= 2 * 7.0 - fumetto.LENTA_S - 1e-6 for a, b in zip(giri, giri[1:]))
    finally:
        _chiudi_pezzi(p)


def test_guasto_tiene_il_testo():
    p = pezzi.Pezzi(lambda wav: "mai")
    try:
        _nutri(p, VOCE, 1.0)
        sessione = {"stato": "ascolto", "pezzi": p}
        testi, risposte = [], ["prima", None]
        _, avanza, ora = _orologio()

        def trascrivi(wav):
            _nutri(p, VOCE, 0.2)
            r = risposte.pop(0)
            if not risposte:
                sessione["stato"] = "ferma"
            return r

        def dormi(s):
            avanza(s)
            if not risposte:
                sessione["stato"] = "ferma"

        f = fumetto.Fumetto(trascrivi, testi.append, dormi=dormi, ora=ora)
        f.avvia(sessione)
        f._thread.join(2)
        assert testi == ["prima"]
    finally:
        _chiudi_pezzi(p)


def test_voce_e_per_fumetto():
    p = pezzi.Pezzi(lambda wav: "uno")
    try:
        _nutri(p, VOCE, 7.0)
        _nutri(p, ZITTO, 0.5)
        voce_fine, quiete, _ = p.voce()
        assert voce_fine == 7 * fumetto.BYTE_SEC and quiete > 0
        _aspetta_pronti(p)
        _nutri(p, VOCE, 1.0)
        testo, pcm, inizio = p.per_fumetto()
        assert testo == "uno" and p.voce()[2] == 1 and p.voce()[1] == 0.0
        assert inizio + len(pcm) == int(8.5 * fumetto.BYTE_SEC)
    finally:
        _chiudi_pezzi(p)


def test_senza_pezzi_non_parte():
    f = fumetto.Fumetto(lambda w: "x", lambda t: None)
    f.avvia({"stato": "ascolto"})
    assert f._thread is None
