"""della dettatura PC: barra a 20 fotogrammi anche su «Registro» e «Penso» e lettere a blocchi
piccoli nel Blocco note con appunti non rimettibili. Solo finti: mai tastiera, appunti o finestre veri."""
import math
import sys
from types import SimpleNamespace

import pytest

from pinflow import appunti_salvati, barra_sopra, scrivi
from pinflow import barra_logica as bl


# ---- 1. animazioni indipendenti dai fotogrammi ----
class _OndaVecchia:
    """La Onda di prima del 21/11, a passi per fotogramma: il riferimento dell'aspetto a 60 fotogrammi."""

    def __init__(self) -> None:
        self.h, self.op, self.lv = [0.0] * bl.N_BARRETTE, [1.0] * bl.N_BARRETTE, 0.0

    def passo(self, stato: str, rms: float, ts_ms: float) -> list[tuple[float, float]]:
        attiva, attesa = stato in ("ascolto", "bloccato", "registro", "agente"), stato in ("attesa", "freddo", "gpu", "muto")
        self.lv += ((bl.livello_voce(rms) if attiva else 0.0) - self.lv) * 0.3
        out = []
        for i in range(bl.N_BARRETTE):
            c = abs(i - (bl.N_BARRETTE - 1) / 2.0)
            osc = 0.55 + 0.45 * math.sin(ts_ms / 95.0 + i * 1.9) * math.sin(ts_ms / 230.0 - i * 0.8)
            t = 0.1 + 0.26 * math.sin(ts_ms / 190.0 - i * 0.75) ** 2 if attesa else self.lv * math.exp(-(c * c) / 18.0) * osc
            self.h[i] += (t - self.h[i]) * (0.38 if t > self.h[i] else 0.13)
            self.op[i] += ((0.0 if attesa and c > 2 else 1.0) - self.op[i]) * 0.16
            out.append((3.0 + 23.0 * min(1.0, self.h[i] * 1.5), max(0.0, min(1.0, self.op[i]))))
        return out


def _voce(t: float) -> float:
    """Gradino: silenzio fino a 0, poi voce che sale e scende piano (come chi parla)."""
    return 0.0 if t < 0.0 else 0.05 + 0.03 * math.sin(t * 7.0)


def _gira(stato: str, fps: int, istanti: tuple[float, ...], prima_s: float = 1.0) -> dict[float, dict]:
    """Assesta lo stato a 60 fotogrammi (le transizioni sono sempre a 60), poi da t=0 va a `fps` e annota i fotogrammi."""
    m = bl.Modello(lambda s: 7.0 * len(s))
    m.imposta(stato, "", "", "g" if stato == "pensa" else "")
    t, out = -prima_s, {}
    while t < -1e-9:
        t += 1.0 / 60.0
        m.passo(1.0 / 60.0, 5000.0 + t * 1000.0, 0.0, 12.0)
    t, n, dt = 0.0, 0, 1.0 / fps
    fine = max(istanti) + 1e-9
    while t < fine:
        n += 1
        t = n * dt
        f = m.passo(dt, 5000.0 + t * 1000.0, _voce(t), 12.0)
        for x in istanti:
            if abs(t - x) < 1e-9:
                out[x] = f
    return out


def test_onda_a_60_fotogrammi_come_prima():
    vecchia, nuova = _OndaVecchia(), bl.Onda()
    for n in range(240):
        t = n / 60.0
        for stato in ("registro",) if n < 120 else ("attesa",):
            a, b = vecchia.passo(stato, _voce(t - 0.3), t * 1000.0), nuova.passo(stato, _voce(t - 0.3), t * 1000.0, 1.0 / 60.0)
            assert max(abs(x - y) for p, q in zip(a, b, strict=True) for x, y in zip(p, q, strict=True)) < 1e-9, n
    assert nuova.passo("registro", 0.05, 0.0) is not None  # senza dt: come una volta, un fotogramma da 1/60 s


def _diff_barre(a: dict, b: dict) -> float:
    return max(abs(p[0] - q[0]) for p, q in zip(a["barre"], b["barre"], strict=True))


def test_registro_barrette_uguali_a_60_e_a_20_fotogrammi(monkeypatch):
    """Gradino della voce: identiche (prima del 21/11 a 20 fotogrammi mancavano fino a 9,6 px su 24 a 0,2 s)."""
    istanti = (0.2, 0.5, 1.0)
    monkeypatch.setattr(sys.modules[__name__], "_voce", lambda t: 0.0 if t < 0.0 else 0.06)
    a, b = _gira("registro", 60, istanti), _gira("registro", 20, istanti)
    for x in istanti:
        assert _diff_barre(a[x], b[x]) < 1e-6, x  # altezze in px: stesse a meno degli arrotondamenti
    assert max(p[0] for p in a[0.2]["barre"]) > 20.0  # a 0,2 s la voce ha già alzato le barrette


def test_registro_voce_che_cambia_quasi_uguale():
    """Voce che sale e scende: a 20 si legge un livello ogni 50 ms invece che ogni 17, lo scarto resta sotto 0,5 px
    (era fino a 10,4 px con i passi per fotogramma)."""
    istanti = (0.2, 0.5, 1.0)
    a, b = _gira("registro", 60, istanti), _gira("registro", 20, istanti)
    assert max(_diff_barre(a[x], b[x]) for x in istanti) < 0.5


def test_livello_voce_indipendente_dal_ritmo_anche_irregolare():
    o60, o_ir = bl.Onda(), bl.Onda()
    for n in range(1, 31):
        o60.passo("registro", 0.05, n * 1000.0 / 60.0, 1.0 / 60.0)
    t = 0.0
    for dt in (0.047, 0.0625) * 4 + (0.5 - 0.047 * 4 - 0.0625 * 4,):  # SetTimer da 50 ms con i tick di Windows
        t += dt
        o_ir.passo("registro", 0.05, t * 1000.0, dt)
    assert t == pytest.approx(0.5)
    assert o_ir.lv == pytest.approx(o60.lv, abs=1e-9)


def test_penso_uguale_a_60_e_a_20_fotogrammi():
    istanti = (0.2, 0.5, 1.0)
    a, b = _gira("pensa", 60, istanti), _gira("pensa", 20, istanti)
    for x in istanti:
        assert a[x]["ms"] == pytest.approx(b[x]["ms"])  # i pallini dipendono solo dal tempo
        for nome, v in a[x]["pezzi"].items():
            assert b[x]["pezzi"][nome] == pytest.approx(v, abs=1e-6), nome
        assert b[x]["w"] == pytest.approx(a[x]["w"], abs=0.01) and b[x]["alfa"] == pytest.approx(a[x]["alfa"], abs=1e-6)
        assert b[x]["chip"]["alfa"] == pytest.approx(a[x]["chip"]["alfa"]) and b[x]["passi"] == a[x]["passi"] is None


def test_dissolvenze_e_molle_seguono_il_tempo_anche_in_transizione():
    """Dall'accensione a «Penso»: anche se un fotogramma arriva lento, a parità di tempo i pezzi sono gli stessi."""
    ris = {}
    for fps in (60, 20):
        m = bl.Modello(lambda s: 7.0 * len(s))
        m.imposta("pensa", "", "", "g")
        for _ in range(int(0.5 * fps)):
            f = m.passo(1.0 / fps, 0.0)
        ris[fps] = f
    for nome, v in ris[60]["pezzi"].items():
        assert ris[20]["pezzi"][nome] == pytest.approx(v, abs=1e-6), nome
    assert ris[20]["w"] == pytest.approx(ris[60]["w"], abs=0.5)  # molla: passi interni da 4 ms, a meno dell'integrazione


def test_registro_e_penso_vanno_a_20_fotogrammi():
    assert "registro" in bl.STATI_QUASI_FERMI and "pensa" in bl.STATI_QUASI_FERMI
    for stato in ("registro", "pensa"):
        m = bl.Modello(lambda s: 80.0)
        m.imposta(stato, "", "", "g")
        assert not m.quasi_fermo()  # transizione: 60
        for i in range(200):
            m.passo(0.016, i * 16.0, 0.05, 3.0)
        assert m.quasi_fermo(), stato
        if stato == "pensa":
            m.sopra = True
            assert not m.quasi_fermo()  # mouse sopra «Penso»: i passi si animano a 60
        timer = []
        b = SimpleNamespace(modello=m, _ms=16, hwnd=1, _u=SimpleNamespace(SetTimer=lambda h, i, ms, f, t=timer: t.append(ms)))
        m.sopra = False
        barra_sopra.regola_ritmo(b, 16)
        assert timer == [barra_sopra.MS_LENTO]


def test_molla_dell_onda_ancora_in_corsa_tiene_60_fotogrammi():
    m = bl.Modello(lambda s: 80.0)
    m.imposta("registro")
    for i in range(200):
        m.passo(0.016, i * 16.0, 0.05, 3.0)
    m.onda_x.x += 3.0  # l'onda scivola ancora verso il suo posto
    assert not m.quasi_fermo()


# ---- 2. Blocco note con appunti non rimettibili: tasti a blocchi piccoli ----
HWND = 4242


class _Lib:
    def __init__(self) -> None:
        self.blocchi: list[list[int]] = []

    def GetAsyncKeyState(self, vk):  # noqa: N802
        return 0

    def GetForegroundWindow(self):  # noqa: N802
        return HWND

    def SendInput(self, n, arr, dim):  # noqa: N802
        self.blocchi.append([arr[j].ki.wScan for j in range(0, n, 2)])
        return n


class _ClipIntoccabile:
    """Appunti finti: qualunque scrittura è un errore."""

    CF_UNICODETEXT = 13

    def __getattr__(self, nome):
        raise AssertionError(f"appunti toccati: {nome}")


def _prepara(monkeypatch, classe: str, completo: bool | None):
    lib = _Lib()
    monkeypatch.setattr(scrivi, "_user32", lib)
    monkeypatch.setattr(scrivi, "_classe", lambda h: classe)
    monkeypatch.setattr(scrivi, "_senza_testo", lambda h: False)
    monkeypatch.setattr(scrivi, "finestra_elevata", lambda h: False)
    salvato = None if completo is None else appunti_salvati.Salvataggio([], completo)
    monkeypatch.setattr(appunti_salvati, "salva", lambda clip_mod=None, dormi=None: salvato)
    copie: list[str] = []
    monkeypatch.setattr(scrivi, "copia_negli_appunti", lambda t, clip_mod=None, dormi=None: copie.append(t) or True)
    incolli: list[str] = []
    monkeypatch.setattr(appunti_salvati, "incolla_e_ripristina", lambda t, *a: incolli.append(t) or "scritto")
    return lib, copie, incolli  # salva finto: anche copia_e_ripristina (vera) non apre mai gli appunti veri


def test_blocco_note_con_file_negli_appunti_scrive_a_blocchi_piccoli(monkeypatch):
    """Dall'08/12 solo con W4 (`ripristina=True`, scrivi_esatto): la dettatura incolla e lascia il testo negli appunti."""
    lib, copie, incolli = _prepara(monkeypatch, "Notepad", completo=False)
    pause: list[float] = []
    testo = "Ciao, questa è una dettatura abbastanza lunga per più blocchi"
    assert scrivi.scrivi_testo(testo, HWND, clip_mod=_ClipIntoccabile(), orologio=lambda: 0.0, dormi=pause.append,
                               ripristina=True) == "scritto"
    unita = scrivi.testo_in_utf16(testo + " ")
    assert [u for b in lib.blocchi for u in b] == unita  # nessuna lettera persa né in più
    assert all(len(b) <= scrivi.UNITA_BLOCCO_PIANO for b in lib.blocchi) and len(lib.blocchi) == math.ceil(len(unita) / 4)
    assert pause == [scrivi.PAUSA_BLOCCO_PIANO_S] * (len(lib.blocchi) - 1)
    assert scrivi.UNITA_BLOCCO_PIANO == 4 and scrivi.PAUSA_BLOCCO_PIANO_S == 0.008
    assert copie == [] and incolli == []  # appunti dell'utente intatti, niente Ctrl+V


def test_blocchi_piccoli_non_spezzano_le_coppie_surrogate(monkeypatch):
    lib, _, _ = _prepara(monkeypatch, "ApplicationFrameWindow", completo=False)
    testo = "abc😀de😀f"
    scrivi.scrivi_testo(testo, HWND, clip_mod=_ClipIntoccabile(), orologio=lambda: 0.0, dormi=lambda s: None, ripristina=True)
    assert [u for b in lib.blocchi for u in b] == scrivi.testo_in_utf16(testo + " ")
    for b in lib.blocchi:
        assert not 0xD800 <= b[-1] <= 0xDBFF  # mai metà emoji alla fine di un blocco
        assert len(b) <= scrivi.UNITA_BLOCCO_PIANO + 1


@pytest.mark.parametrize("classe, completo", [("Chrome_WidgetWin_1", False), ("Edit", None), ("Notepad", None)])
def test_percorso_normale_invariato(monkeypatch, classe, completo):
    lib, copie, incolli = _prepara(monkeypatch, classe, completo)
    pause: list[float] = []
    testo = "x" * 150
    esito = scrivi.scrivi_testo(testo, HWND, clip_mod=None, orologio=lambda: 0.0, dormi=pause.append)
    if classe == "Notepad":  # appunti illeggibili (salva None): Ctrl+V come prima
        assert esito == "scritto" and incolli == [testo + " "] and lib.blocchi == []
        return
    assert esito == "scritto" and [len(b) for b in lib.blocchi] == [64, 64, 23] and pause == [0.002, 0.002]
    assert incolli == [] and copie == [testo + " "]  # (cambio approvato): resta negli appunti anche con file


def test_blocco_note_con_appunti_rimettibili_incolla_come_prima(monkeypatch):
    lib, _, incolli = _prepara(monkeypatch, "Notepad", True)
    assert scrivi.scrivi_testo("ciao", HWND, clip_mod=None, orologio=lambda: 0.0, dormi=lambda s: None) == "scritto"
    assert incolli == ["ciao "] and lib.blocchi == []
