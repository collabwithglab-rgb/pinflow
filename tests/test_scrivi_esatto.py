"""DET-02 W3/W10: incolla esatto con gli a capo. Appunti e Windows finti, mai quelli veri."""
from pinflow import scrivi_esatto as se

NIENTE = lambda _s: None  # noqa: E731


class Clip:
    """Appunti finti con lettura: {formato: valore}. 13 = testo, 15 = lista di file (non rimettibile)."""

    def __init__(self, dati=None):
        self.dati, self.seq, self.formati = dict(dati or {}), 1, {}

    def OpenClipboard(self): pass
    def CloseClipboard(self): pass

    def EnumClipboardFormats(self, f=0):
        ks = list(self.dati)
        if f == 0:
            return ks[0] if ks else 0
        i = ks.index(f) + 1
        return ks[i] if i < len(ks) else 0

    def GetClipboardData(self, f): return self.dati[f]

    def EmptyClipboard(self):
        self.dati.clear()
        self.seq += 1

    def SetClipboardData(self, f, v):
        self.dati[f] = v
        self.seq += 1

    def RegisterClipboardFormat(self, nome): return self.formati.setdefault(nome, 50000 + len(self.formati))
    def GetClipboardSequenceNumber(self): return self.seq


class U32:
    def __init__(self, clip, hwnd=101, mod=False):
        self.clip, self.hwnd, self.mod, self.incollati, self.tasti = clip, hwnd, mod, [], 0

    def GetForegroundWindow(self): return self.hwnd
    def GetAsyncKeyState(self, vk): return 0x8000 if self.mod else 0

    def SendInput(self, n, arr, cb):
        if n == 4 and arr[1].ki.wVk == 0x56:  # Ctrl+V: l'app legge gli appunti adesso
            self.incollati.append(self.clip.dati.get(13))
        else:
            self.tasti += n
        return n


def test_a_capo_normalizzati_e_testo_vuoto():
    assert se.normalizza_a_capo("Ciao,\r\nAlessia\rfine") == "Ciao,\r\nAlessia\r\nfine"
    assert se.normalizza_a_capo(" paragrafo intero\n") == " paragrafo intero\r\n"  # testa e coda restano com'erano
    assert se.normalizza_a_capo("  rientro\n  due") == "  rientro\r\n  due"  # gli spazi dentro restano
    assert se.normalizza_a_capo(" \n ") == "" and se.normalizza_a_capo(None) == ""
    assert se.incolla_esatto("  \n", 101, user32=U32(Clip()), clip_mod=Clip(), dormi=NIENTE) == "vuoto"


def test_incolla_con_gli_a_capo_e_lascia_il_testo_negli_appunti():
    # cambio approvato dall'utente: il testo scritto resta negli appunti (Ctrl+V lo reincolla, Win+V lo ritrova)
    clip = Clip({13: "vecchio"})
    u = U32(clip)
    assert se.incolla_esatto("Saluti,\nAlessia", 101, user32=u, clip_mod=clip, dormi=NIENTE) == "scritto"
    assert u.incollati == ["Saluti,\r\nAlessia"] and u.tasti == 0  # mai tasti: un a capo incollato non è un Invio
    assert clip.dati[13] == "Saluti,\r\nAlessia"


def test_incolla_con_w4_acceso_rimette_gli_appunti(monkeypatch):
    monkeypatch.setattr(se.scrivi, "RIPRISTINA_APPUNTI", True)
    clip = Clip({13: "vecchio"})
    u = U32(clip)
    assert se.incolla_esatto("Saluti,\nAlessia", 101, user32=u, clip_mod=clip, dormi=NIENTE) == "scritto"
    assert clip.dati[13] == "vecchio"


def test_finestra_cambiata_o_modificatori_giu_resta_negli_appunti():
    clip = Clip({13: "vecchio"})
    u = U32(clip, hwnd=999)
    assert se.incolla_esatto("a\nb", 101, user32=u, clip_mod=clip, dormi=NIENTE) == "appunti"
    assert u.incollati == [] and clip.dati[13] == "a\r\nb"
    tempi = iter([0.0, 1.0, 2.5])
    u2 = U32(clip, mod=True)
    assert se.incolla_esatto("x", 101, user32=u2, clip_mod=clip, orologio=lambda: next(tempi), dormi=NIENTE) == "appunti"
    assert u2.incollati == []
    assert se.incolla_esatto("x", 0, user32=U32(clip), clip_mod=clip, dormi=NIENTE) == "appunti"  # nessuna finestra nota


def test_appunti_con_file_senza_w4_si_incolla_e_resta_il_testo():
    # con W4 spento anche coi file negli appunti il testo si incolla e resta lì
    clip = Clip({15: ("C:/a.txt",)})
    u = U32(clip)
    assert se.incolla_esatto("una riga", 101, user32=u, clip_mod=clip, dormi=NIENTE) == "scritto"
    assert u.incollati == ["una riga"] and u.tasti == 0 and clip.dati[13] == "una riga"


def test_appunti_con_file_una_riga_coi_tasti_piu_righe_incollate(monkeypatch):
    monkeypatch.setattr(se.scrivi, "RIPRISTINA_APPUNTI", True)  # solo con W4 acceso
    clip = Clip({15: ("C:/a.txt",)})
    u = U32(clip)
    assert se.incolla_esatto("una riga", 101, user32=u, clip_mod=clip, dormi=NIENTE) == "scritto"
    assert u.incollati == [] and u.tasti > 0 and clip.dati == {15: ("C:/a.txt",)}  # appunti dell'utente intatti
    u2 = U32(clip)
    assert se.incolla_esatto("due\nrighe", 101, user32=u2, clip_mod=clip, dormi=NIENTE) == "scritto"
    assert u2.incollati == ["due\r\nrighe"] and u2.tasti == 0
