"""DET-02 C2 (domanda sul testo selezionato) e C6 (risposta letta ad alta voce). Tutto finto: niente appunti
veri, niente tasti veri, niente voce vera."""
import time
from pathlib import Path

from pinflow import app, impostazioni
from pinflow import cattura_selezione as cs
from pinflow.tasto_agente import AGENTE
from pinflow.voce_risposta import FRASE_PROVA, Motore, MotoreWindows, VoceRisposta, pulisci_per_voce
from tests.test_appunti import ClipFinta

HWND = 77


class Orologio:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def dormi(self, s):
        self.t += s


class LibFinta:
    """user32 finto: modificatori, primo piano, SendInput (= Ctrl+C: l'app mette la selezione negli appunti)."""

    def __init__(self, clip, selezione="", premuti=(), primo=HWND, dopo_ms=30, ck=None):
        self.clip, self.sel, self.premuti, self.primo, self.inviati, self.ck, self.dopo = clip, selezione, set(premuti), primo, 0, ck, dopo_ms

    def GetAsyncKeyState(self, vk):
        return 0x8000 if vk in self.premuti else 0

    def GetForegroundWindow(self):
        return self.primo

    def SendInput(self, n, ev, dim):
        self.inviati += 1
        if self.sel:
            if self.ck:
                self.ck.t += self.dopo / 1000  # l'app ci mette un po' a copiare
            self.clip.EmptyClipboard()
            self.clip.SetClipboardData(13, self.sel)
        return n


def _cattura(lib, clip, ck, **kw):
    kw.setdefault("elevata", lambda h: False)
    kw.setdefault("classe", lambda h: "Notepad")
    return cs.cattura(HWND, lib=lib, clip_mod=clip, orologio=ck, dormi=ck.dormi, **kw)


def test_cattura_legge_la_selezione_e_rimette_gli_appunti_com_erano():
    ck, clip = Orologio(), ClipFinta({13: "copiato prima", 49300: b"xyz"})
    r = _cattura(LibFinta(clip, "il testo scelto", ck=ck), clip, ck)
    assert r.testo == "il testo scelto" and not r.troncato
    assert clip.dati == {13: "copiato prima", 49300: b"xyz"}  # appunti di prima intatti
    assert 20 <= r.ms <= 120  # costo misurato con orologio finto: 30 ms di copia + 20 di attesa


def test_senza_selezione_costa_l_attesa_massima_e_non_tocca_gli_appunti():
    ck, clip = Orologio(), ClipFinta({13: "prima"})
    r = _cattura(LibFinta(clip, ""), clip, ck)
    assert r.testo == "" and clip.dati == {13: "prima"} and clip.sets == []
    assert int(cs.ATTESA_COPIA_S * 1000) <= r.ms <= 300  # è il costo del caso comune, ma gira in parallelo alla trascrizione


def test_aspetta_il_rilascio_di_ctrl_alt_ma_non_oltre_2_secondi():
    ck, clip = Orologio(), ClipFinta({13: "p"})
    lib = LibFinta(clip, "x", premuti={0xA2, 0xA4}, ck=ck)
    assert _cattura(lib, clip, ck) is None and lib.inviati == 0 and ck.t >= 2.0  # Alt giù: niente Ctrl+C simulato
    lib2 = LibFinta(clip, "x", premuti={0xA4}, ck=ck)
    orig = lib2.GetAsyncKeyState
    lib2.GetAsyncKeyState = lambda vk: (lib2.premuti.clear() or 0) if ck.t > 0.1 else orig(vk)  # rilasciati dopo 0,1 s
    assert _cattura(lib2, clip, ck).testo == "x" and lib2.inviati == 1


def test_mai_su_amministratore_desktop_terminale_o_altra_finestra():
    for kw in ({"elevata": lambda h: True}, {"classe": lambda h: "Progman"}, {"classe": lambda h: "CASCADIA_HOSTING_WINDOW_CLASS"},
               {"classe": lambda h: "ConsoleWindowClass"}):
        ck, clip = Orologio(), ClipFinta({13: "p"})
        lib = LibFinta(clip, "x", ck=ck)
        assert _cattura(lib, clip, ck, **kw) is None and lib.inviati == 0
    ck, clip = Orologio(), ClipFinta({13: "p"})
    lib = LibFinta(clip, "x", primo=5, ck=ck)  # il fuoco è altrove e non si riesce a riportarlo
    assert _cattura(lib, clip, ck) is None and lib.inviati == 0
    assert cs.cattura(0, lib=lib) is None


def test_appunti_non_ripristinabili_o_nuova_registrazione_niente_cattura():
    ck, clip = Orologio(), ClipFinta({15: ("C:/a.txt",)})  # lista di file: non si rimette identica
    lib = LibFinta(clip, "x", ck=ck)
    assert _cattura(lib, clip, ck) is None and lib.inviati == 0
    clip2 = ClipFinta({13: "p"})
    lib2 = LibFinta(clip2, "x", ck=ck)
    assert _cattura(lib2, clip2, ck, continua=lambda: False) is None and lib2.inviati == 0  # è partita un'altra registrazione


def test_selezione_troncata_a_8000_e_domanda_composta():
    ck, clip = Orologio(), ClipFinta({13: "p"})
    r = _cattura(LibFinta(clip, "a" * 9000, ck=ck), clip, ck)
    assert len(r.testo) == 8000 and r.troncato
    invio, mostra = cs.componi_domanda("spiegamelo", cs.Selezione("Il testo", False))
    assert invio == f"spiegamelo\n\nTesto selezionato:\n«««Il testo»»»\n{cs.AVVISO_SELEZIONE}" and mostra == "📎 selezione · spiegamelo"
    assert "troncata" in cs.componi_domanda("d", r)[0]
    assert cs.componi_domanda("d", None) == ("d", "d") and cs.componi_domanda("d", cs.Selezione("")) == ("d", "d")


def test_pulisci_per_voce():
    t = pulisci_per_voce("## Titolo\n- **Punto** uno 😀\n- vedi [la guida](https://x.it/lungo/link?a=1) e https://y.it/z\n```py\nx=1\n```\nFine `codice`.")
    assert "http" not in t and "*" not in t and "#" not in t and "😀" not in t and "x=1" not in t
    assert "Titolo" in t and "Punto uno" in t and "la guida" in t and "codice" in t
    assert pulisci_per_voce("😀 https://a.b") == "" and len(pulisci_per_voce("Frase. " * 2000)) <= 3500


class ProcFinto:
    def __init__(self):
        self.scritto, self.vivo, self.chiuso = b"", True, False
        self.stdin = self

    def write(self, b):
        self.scritto += b

    def close(self):
        self.chiuso = True

    def poll(self):
        return None if self.vivo else 0

    def kill(self):
        self.vivo = False


def _voce(procs, imp=None, voci=("Microsoft Elsa Desktop",)):
    mw = MotoreWindows(lambda cmd: procs.append((cmd, ProcFinto())) or procs[-1][1], lambda: list(voci))
    return VoceRisposta(lambda: imp or {}, {"windows": lambda: mw})


def test_voce_risposta_parla_e_si_ferma():
    procs = []
    v = _voce(procs)
    assert v.parla("**Ciao** a tutti 😀") and v.in_corso()
    assert procs[0][0][0] == "powershell" and "SelectVoice" in procs[0][0][-1]
    assert procs[0][1].scritto == b"Microsoft Elsa Desktop\nCiao a tutti"  # prima riga = voce, poi il testo
    v.parla("Seconda risposta")  # sostituisce la prima
    assert not procs[0][1].vivo and v.in_corso()
    v.ferma()
    assert not procs[1][1].vivo and not v.in_corso()
    assert not v.parla("🙂")  # niente da leggere


def test_voce_scelta_prova_e_motore_sostituibile():
    procs = []
    v = _voce(procs, {"voce_nome": "Altra Voce\nrm -rf", "voce_motore": "sconosciuto"}, voci=("A", "B"))
    el = v.elenco()
    assert [x["id"] for x in el["voci"]][:2] == ["windows:A", "windows:B"] and el["voci"][2]["nome"].endswith("da installare") and el["scelta"] == "windows:Altra Voce rm -rf"
    assert v.prova("Microsoft Elsa Desktop") and procs[0][1].scritto.decode() == "Microsoft Elsa Desktop\n" + FRASE_PROVA
    assert v.prova() and procs[1][1].scritto.decode().split("\n", 1)[0] == "Altra Voce rm -rf"  # spazi compressi: il nome resta su una riga
    spia = []

    class Neurale(Motore):
        def parla(self, testo, voce):
            spia.append((testo, voce))
            return True

    v2 = VoceRisposta(lambda: {"voce_motore": "neurale", "voce_nome": "Kokoro"}, {"windows": MotoreWindows, "neurale": Neurale})
    assert v2.parla("Ciao") and spia == [("Ciao", "Kokoro")]


def test_voce_risposta_spenta_di_default():
    assert impostazioni.predefiniti()["voce_risposta"] is False
    assert impostazioni.normalizza({"voce_risposta": True})["voce_risposta"] is True
    assert impostazioni.normalizza({"voce_risposta": "si"})["voce_risposta"] is False
    base = impostazioni.predefiniti()
    assert base["voce_nome"] == "windows:Microsoft Elsa Desktop" and base["voce_riserva"] == "kokoro:im_nicola" and base["voce_motore"] == "windows"
    n = impostazioni.normalizza({"voce_nome": "  Microsoft   Cosimo ", "voce_motore": "x"})
    assert n["voce_nome"] == "Microsoft Cosimo" and n["voce_motore"] == "windows"


class VoceSpia:
    def __init__(self):
        self.lette, self.fermate = [], 0

    def parla(self, t, riservata=False):
        self.lette.append(t)

    def ferma(self):
        self.fermate += 1

    def prepara(self, riservata=False):
        self.preparate = getattr(self, "preparate", 0) + 1

    def lascia(self):
        self.lasciate = getattr(self, "lasciate", 0) + 1


class _GancioFinto:
    def __init__(self, su_evento, mod):
        pass

    def accendi(self, m):
        pass

    def spegni(self):
        pass


def _app(tmp_path: Path, inviate, **kw):
    a = app.AppDettatura(file_impostazioni=tmp_path / "i.json", file_statistiche=tmp_path / "s.json", fn_finestra=lambda: HWND,
                         fn_registra=lambda **k: {"esito": "annullato"}, fn_trascrivi=lambda *x: "spiegamelo",
                         fn_scalda=lambda *x: {"caldo": True}, fn_stato_motore=lambda: {"caldo": True}, fn_vk_e8=lambda: 2,
                         fn_suono=lambda n: None, fn_gancio=_GancioFinto,
                         fn_agente=lambda t, c, s: inviate.append(t) or {"ok": True, "testo": "Risposta **lunga**"}, **kw)
    a.voce = VoceSpia()
    return a


def _p_premuto(a, stato="ferma"):
    s = {"stato": stato, "hwnd": HWND, "cerca": False}
    a._sessione = s
    a._evento_gancio(AGENTE, 0)
    a._sessione = None
    return s


def test_con_p_la_selezione_viene_allegata_e_si_vede_nella_scheda(tmp_path: Path):
    inviate, viste, chiamate = [], [], []
    a = _app(tmp_path, inviate)
    try:
        a.fn_selezione = lambda h, continua: chiamate.append((h, continua())) or cs.Selezione("brano scelto", False, 40)
        a.su_agente = viste.append
        a._agente_selezione(_p_premuto(a))
        a._chiedi_agente("spiegamelo", "g")
        assert chiamate == [(HWND, True)]
        assert inviate == [f"spiegamelo\n\nTesto selezionato:\n«««brano scelto»»»\n{cs.AVVISO_SELEZIONE}"]
        assert [v["domanda"] for v in viste if "domanda" in v] == ["📎 selezione · spiegamelo"] * 2  # pensa + risposta
    finally:
        a.chiudi()


def test_senza_p_o_annullando_la_selezione_non_si_cattura(tmp_path: Path):
    inviate, chiamate = [], []
    a = _app(tmp_path, inviate)
    try:
        a.fn_selezione = lambda h, continua: chiamate.append(h) or cs.Selezione("mai", False)
        a._agente_selezione({"stato": "ferma", "hwnd": HWND, "cerca": False})  # dettatura normale
        s = _p_premuto(a, "annulla")
        a._agente_selezione(s)  # P premuta ma annullata
        time.sleep(0.05)
        assert chiamate == []
        a._chiedi_agente("domanda", "g")
        assert inviate == ["domanda"]  # nessuna selezione di giri precedenti
    finally:
        a.chiudi()


def test_cattura_che_fallisce_non_blocca_la_domanda(tmp_path: Path):
    inviate = []
    a = _app(tmp_path, inviate)
    try:
        def rotta(h, c):
            raise OSError("appunti")

        a.fn_selezione = rotta
        a._agente_selezione(_p_premuto(a))
        a._chiedi_agente("domanda", "g")
        assert inviate == ["domanda"]
    finally:
        a.chiudi()


def test_c6_legge_solo_se_acceso_e_mai_mentre_registri_e_si_ferma(tmp_path: Path):
    inviate = []
    a = _app(tmp_path, inviate)
    try:
        a._chiedi_agente("d", "g")
        assert a.voce.lette == []  # spenta di default
        a.impostazioni["voce_risposta"] = True
        a._sessione = {"stato": "registra", "hwnd": HWND, "cerca": False}  # sta registrando
        a._chiedi_agente("d", "g")
        assert a.voce.lette == []
        a._sessione = None
        a._chiedi_agente("d", "g")
        assert a.voce.lette == ["Risposta **lunga**"]  # il testo si ripulisce dentro VoceRisposta
        prima = a.voce.fermate
        a.chiudi_scheda()  # X, Esc (CHIUDI del gancio) o 60 s
        a._agente_inizio({"cerca": False})  # nuova dettatura
        assert a.voce.fermate == prima + 2
    finally:
        a.chiudi()
