"""DET-02 W4 (appunti rimessi) e W5 (tasti globali): appunti, Windows e app finti, mai quelli veri."""
from types import SimpleNamespace

from pinflow import appunti_salvati as a
from pinflow import impostazioni
from pinflow.app import AppDettatura
from pinflow.tasti_globali import TastiGlobaliMixin
from pinflow.tasto import INIZIA, INIZIA_BLOCCA, Tasto

NIENTE = lambda _s: None  # noqa: E731


class ClipFinta:
    """Appunti finti con API di lettura. `dati` = {formato: valore}; `ordine` = formati elencati da Enum."""

    def __init__(self, dati=None, rotti=(), occupata=0):
        self.dati, self.rotti, self.occupata = dict(dati or {}), set(rotti), occupata
        self.seq, self.aperta, self.formati, self.sets = 1, False, {}, []

    def OpenClipboard(self):
        if self.occupata > 0:
            self.occupata -= 1
            raise OSError("occupata")
        self.aperta = True

    def CloseClipboard(self):
        self.aperta = False

    def EnumClipboardFormats(self, f=0):
        ks = list(self.dati)
        if f == 0:
            return ks[0] if ks else 0
        i = ks.index(f) + 1
        return ks[i] if i < len(ks) else 0

    def GetClipboardData(self, f):
        if f in self.rotti:
            raise OSError("rendering ritardato")
        return self.dati[f]

    def EmptyClipboard(self):
        self.dati.clear()
        self.seq += 1

    def SetClipboardData(self, f, v):
        self.dati[f] = v
        self.sets.append(f)
        self.seq += 1

    def RegisterClipboardFormat(self, nome):
        return self.formati.setdefault(nome, 50000 + len(self.formati))

    def GetClipboardSequenceNumber(self):
        return self.seq


def _copia(clip):
    def f(testo, clip_mod=None, dormi=None):
        clip.EmptyClipboard()
        clip.SetClipboardData(13, testo)
        return True
    return f


def test_salva_formati_immagine_html_e_testo_e_salta_i_derivati():
    clip = ClipFinta({13: "ciao", 1: b"ciao\x00", 8: b"DIB", 2: 12345, 49000: b"<b>x</b>"})
    s = a.salva(clip, NIENTE)
    assert s.completo and s.formati == [(13, "ciao"), (8, b"DIB"), (49000, b"<b>x</b>")]  # 1 e 2 sono derivati


def test_salva_incompleto_con_file_handle_o_formato_illeggibile():
    assert not a.salva(ClipFinta({13: "x", 15: ("C:/a.txt",)}), NIENTE).completo  # CF_HDROP
    assert not a.salva(ClipFinta({3: 77}), NIENTE).completo  # metafile a handle
    assert not a.salva(ClipFinta({13: "x", 49001: b"r"}, rotti={49001}), NIENTE).completo
    assert not a.salva(ClipFinta({13: "x"}, occupata=9), NIENTE).completo  # mai aperta: non si tocca
    assert a.salva(SimpleNamespace(), NIENTE) is None  # modulo senza API di lettura


def test_incolla_e_ripristina_rimette_il_vecchio_dopo_l_attesa():
    clip = ClipFinta({13: "vecchio", 8: b"IMG"})
    s = a.salva(clip, NIENTE)
    attese, incolli = [], []
    esito = a.incolla_e_ripristina("nuovo ", s, _copia(clip), lambda: incolli.append(clip.dati[13]) or True, clip, attese.append)
    assert esito == "scritto" and incolli == ["nuovo "]  # l'app ha visto il testo nuovo
    assert attese == [a.ATTESA_INCOLLA_S] and 0.15 <= a.ATTESA_INCOLLA_S <= 0.3
    assert clip.dati == {13: "vecchio", 8: b"IMG"}


def test_incolla_fallita_lascia_il_testo_negli_appunti():
    clip = ClipFinta({13: "vecchio"})
    s = a.salva(clip, NIENTE)
    assert a.incolla_e_ripristina("nuovo ", s, _copia(clip), lambda: False, clip, NIENTE) == "appunti"
    assert clip.dati == {13: "nuovo "}


def test_non_ripristina_se_l_utente_ha_copiato_altro_nell_attesa():
    clip = ClipFinta({13: "vecchio"})
    s = a.salva(clip, NIENTE)

    def utente_copia(_secondi):
        clip.dati[13] = "copiato dall'utente"
        clip.seq += 1

    a.incolla_e_ripristina("nuovo ", s, _copia(clip), lambda: True, clip, utente_copia)
    assert clip.dati[13] == "copiato dall'utente"


def test_copia_e_ripristina_incompleto_non_tocca_nulla_e_legacy_senza_api():
    clip = ClipFinta({15: ("C:/a.txt",), 13: "x"})
    a.copia_e_ripristina("nuovo ", _copia(clip), clip, NIENTE)
    assert clip.dati == {15: ("C:/a.txt",), 13: "x"} and clip.sets == []
    finta = SimpleNamespace(copiato=[])
    a.copia_e_ripristina("t ", lambda t, clip_mod=None: finta.copiato.append(t) or True, finta, NIENTE)
    assert finta.copiato == ["t "]  # come prima: resta il testo


def test_copia_e_ripristina_diretto_rimette_il_vecchio():
    clip = ClipFinta({13: "vecchio"})
    a.copia_e_ripristina("scritto ", _copia(clip), clip, NIENTE)
    assert clip.dati == {13: "vecchio"} and clip.sets.count(13) == 2


def test_scrivi_testo_diretto_rimette_gli_appunti_solo_con_w4():
    """Cambio approvato l'la dettatura lascia il testo negli appunti; W4 (rimetterli) solo a richiesta (scrivi_esatto)."""
    from pinflow import scrivi

    class U32:
        def GetForegroundWindow(self): return 101
        def GetAsyncKeyState(self, vk): return 0
        def SendInput(self, n, arr, cb): return n

    clip = ClipFinta({13: "vecchio"})
    assert scrivi.scrivi_testo("Ciao", 101, user32=U32(), clip_mod=clip, dormi=NIENTE, ripristina=True) == "scritto"
    assert clip.dati == {13: "vecchio"}
    assert scrivi.scrivi_testo("Ciao", 101, user32=U32(), clip_mod=clip, dormi=NIENTE) == "scritto"
    assert clip.dati[13] == "Ciao " and not scrivi.RIPRISTINA_APPUNTI


# ---- W5 ----
def test_impostazioni_nuove_combinazioni_predefinite_e_normalizzate():
    p = impostazioni.predefiniti()
    assert p["tasto_ultima"] == [0xA2, 0xA4, 0x56] and p["tasto_annulla_ai"] == [0xA2, 0xA4, 0x5A]
    n = impostazioni.normalizza({"tasto_ultima": [0xA2, 0xA4, 0x4C], "tasto_annulla_ai": "male"})
    assert n["tasto_ultima"] == [0xA2, 0xA4, 0x4C] and n["tasto_annulla_ai"] == p["tasto_annulla_ai"]


def _app(tmp_path, **kw):
    return AppDettatura(file_impostazioni=tmp_path / "i.json", file_statistiche=tmp_path / "s.json",
                        fn_finestra=lambda: 7, fn_suono=lambda n: None, **kw)


def test_tocco_ctrl_alt_v_riconosciuto_dalla_macchina_a_stati(tmp_path):
    app = _app(tmp_path)
    try:
        t: Tasto = app.tasto_ultima
        assert t.passo({0xA2, 0xA4, 0x56}, 0) is None
        assert t.passo(set(), 40) == INIZIA_BLOCCA
        assert app.tasto_annulla_ai.passo({0xA2, 0xA4, 0x5A}, 0) is None
    finally:
        app.chiudi()


def test_reincolla_ultima_usa_l_ultimo_testo_nella_finestra_attiva(tmp_path):
    scritti = []
    app = _app(tmp_path, fn_scrivi=lambda t, h: scritti.append((t, h)) or "scritto")
    try:
        assert app.reincolla_ultima() == "vuoto" and scritti == []
        app.dettature.appendleft({"testo": "primo", "esito": "scritto"})
        app.dettature.appendleft({"testo": "secondo", "esito": "scritto"})
        assert app.reincolla_ultima() == "scritto" and scritti == [("secondo", 7)]
    finally:
        app.chiudi()


def test_eventi_globali_rispettano_pausa_e_spento_e_annulla_correzione_opzionale(tmp_path):
    app = _app(tmp_path)
    try:
        app._fn_premuti = lambda vks: False  # tasti già rilasciati
        chiamate = []
        app.annulla_correzione = lambda: chiamate.append(1) or "sostituito"
        assert app.annulla_correzione_da_tasto() == "sostituito" and chiamate == [1]
        app.annulla_correzione = lambda: "niente"
        assert app.annulla_correzione_da_tasto() == "niente"
        del app.annulla_correzione  # resta il metodo di classe; su un oggetto senza metodo non succede nulla
        assert TastiGlobaliMixin.annulla_correzione_da_tasto(SimpleNamespace()) == "niente"
        app.pausa_tasti = True
        assert app._tasto_globale_ok(INIZIA) is False
        app.pausa_tasti = False
        assert app._tasto_globale_ok("FERMA") is False and app._tasto_globale_ok(INIZIA) is True
        app.aggiorna_impostazioni({"tasto_ultima": [0xA2, 0xA4, 0x4C]})
        assert app.tasto_ultima.combinazione == {0xA2, 0xA4, 0x4C}
        assert len(app.coppie_tasti_globali()) == 2
    finally:
        app.chiudi()


def test_reincolla_preferisce_ultima_dettatura_finale(tmp_path):
    scritti = []
    app = _app(tmp_path, fn_scrivi=lambda t, h: scritti.append(t) or "scritto")
    try:
        app.dettature.appendleft({"testo": "vecchio", "esito": "scritto"})
        app.ultima_dettatura = {"finale": "grezzo rimesso"}
        app.reincolla_ultima()
        assert scritti == ["grezzo rimesso"]
        assert impostazioni.predefiniti()["invio_a_voce"] is True
        assert impostazioni.normalizza({"invio_a_voce": False})["invio_a_voce"] is False
    finally:
        app.chiudi()
