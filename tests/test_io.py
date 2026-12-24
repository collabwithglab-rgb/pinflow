"""test microfono.py e scrivi.py con WinDLL e appunti finti."""
import ctypes
import io
import struct
import wave

from pinflow import microfono, scrivi
from pinflow.tasto import INPUT


def test_sizeof_input_e_utf16_con_accenti_ed_emoji():
    if ctypes.sizeof(ctypes.c_void_p) == 8:
        assert ctypes.sizeof(INPUT) == 40
    # "è" (1 unità UTF-16: 0x00E8) + emoji "🚀" (U+1F680 -> coppia surrogata 0xD83D, 0xDE80)
    unita = scrivi.testo_in_utf16("è🚀 ")
    assert unita == [0x00E8, 0xD83D, 0xDE80, 0x0020]
    arr = scrivi.costruisci_eventi_unicode(unita)
    assert len(arr) == 8
    assert arr[0].ki.wScan == 0x00E8 and arr[0].ki.dwFlags == scrivi.KEYEVENTF_UNICODE
    assert arr[1].ki.wScan == 0x00E8 and (arr[1].ki.dwFlags & 0x0002) != 0
    assert arr[2].ki.wScan == 0xD83D and arr[4].ki.wScan == 0xDE80


def test_scrivi_diretto_e_ripieghi_appunti_con_formati_esclusione():
    class _ClipFinto:
        CF_UNICODETEXT = 13

        def __init__(self):
            self.dati = {}
            self.formati = {}
            self.chiuso = False

        def OpenClipboard(self):
            self.chiuso = False

        def EmptyClipboard(self):
            self.dati.clear()

        def RegisterClipboardFormat(self, nome: str) -> int:
            self.formati[nome] = 50000 + len(self.formati)
            return self.formati[nome]

        def SetClipboardData(self, fmt: int, val):
            self.dati[fmt] = val

        def CloseClipboard(self):
            self.chiuso = True

    class _User32Finto:
        def __init__(self, hwnd=101, mod_bloccati=False, parziale=False):
            self.hwnd = hwnd
            self.mod_bloccati = mod_bloccati
            self.parziale = parziale
            self.inviati = []

        def GetForegroundWindow(self):
            return self.hwnd

        def GetAsyncKeyState(self, vk):
            return 0x8000 if self.mod_bloccati else 0

        def SendInput(self, n, arr, cb):
            assert cb == ctypes.sizeof(INPUT)
            self.inviati.append([arr[i].ki.wScan for i in range(n)])
            return n - 1 if self.parziale else n

    clip = _ClipFinto()
    u_ok = _User32Finto(hwnd=101)
    assert scrivi.scrivi_testo("Ciao!", hwnd_atteso=101, user32=u_ok, clip_mod=clip) == "scritto"
    # Spazio finale aggiunto ("Ciao! " = 6 unità UTF-16 = 12 eventi down/up)
    assert len(u_ok.inviati[0]) == 12 and u_ok.inviati[0][-1] == 0x0020

    # Finestra cambiata -> appunti con i 3 formati di esclusione Win+V
    u_diversa = _User32Finto(hwnd=999)
    assert scrivi.scrivi_testo("Testo segreto", hwnd_atteso=101, user32=u_diversa, clip_mod=clip) == "appunti"
    assert clip.dati[13] == "Testo segreto "
    for nome_fmt in scrivi.FORMATI_ESCLUSIONE_APPUNTI:
        fmt_id = clip.formati[nome_fmt]
        assert clip.dati[fmt_id] == b"\x00\x00\x00\x00"
    assert clip.chiuso is True

    # Modificatori mai rilasciati entro 2 s -> ripiego appunti
    orologio_vals = iter([0.0, 1.0, 2.5])
    u_mod = _User32Finto(hwnd=101, mod_bloccati=True)
    esito_mod = scrivi.scrivi_testo(
        "Con mod",
        hwnd_atteso=101,
        user32=u_mod,
        clip_mod=clip,
        orologio=lambda: next(orologio_vals),
        dormi=lambda _: None,
    )
    assert esito_mod == "appunti"

    # SendInput restituisce meno eventi -> ripiego appunti
    u_parz = _User32Finto(hwnd=101, parziale=True)
    assert scrivi.scrivi_testo("Parziale", hwnd_atteso=101, user32=u_parz, clip_mod=clip) == "appunti"


class _WinmmFinto:
    def __init__(self, campioni_per_giro: bytes, giri: int = 10):
        self.campioni = campioni_per_giro
        self.giri = giri
        self.passo = 0
        self.unprepared = 0
        self.closed = False
        self.reset_called = False
        self._ptrs = []

    def waveInGetNumDevs(self):
        return 1

    def waveInGetDevCapsW(self, idx, ptr_caps, size):
        caps = ctypes.cast(ptr_caps, ctypes.POINTER(microfono.WAVEINCAPSW)).contents
        caps.szPname = "Microfono USB Test"
        return 0

    def waveInOpen(self, phwave, dev, pwfx, cb, inst, flags):
        assert flags == microfono.CALLBACK_NULL
        wfx = ctypes.cast(pwfx, ctypes.POINTER(microfono.WAVEFORMATEX)).contents
        assert wfx.nSamplesPerSec == 16000 and wfx.nChannels == 1 and wfx.wBitsPerSample == 16
        return 0

    def waveInPrepareHeader(self, hwave, phdr, size):
        return 0

    def waveInAddBuffer(self, hwave, phdr, size):
        hdr = ctypes.cast(phdr, ctypes.POINTER(microfono.WAVEHDR)).contents
        if self.passo < self.giri:
            n = len(self.campioni)
            ctypes.memmove(hdr.lpData, self.campioni, n)
            hdr.dwBytesRecorded = n
            hdr.dwFlags |= microfono.WHDR_DONE
            self.passo += 1
        return 0

    def waveInStart(self, hwave):
        return 0

    def waveInReset(self, hwave):
        self.reset_called = True
        return 0

    def waveInUnprepareHeader(self, hwave, phdr, size):
        self.unprepared += 1
        return 0

    def waveInClose(self, hwave):
        self.closed = True
        return 0


def test_microfono_registrazione_scarto_muto_limiti_e_elenco():
    voce_pcm = struct.pack("<800h", *([6000] * 800))  # 50 ms di segnale forte
    silenzio_pcm = struct.pack("<800h", *([0] * 800))

    # 1. Elenco microfoni
    w_el = _WinmmFinto(voce_pcm, giri=1)
    mics = microfono.elenco_microfoni(winmm=w_el)
    assert len(mics) == 2 and mics[1]["nome"] == "Microfono USB Test"

    # 2. Registrazione valida (>= 0.3 s) + cleanup garantito in finally
    t = [0.0]

    def _orologio():
        t[0] += 0.08
        return t[0]

    w_ok = _WinmmFinto(voce_pcm, giri=10)  # 10 * 50 ms = 0.5 s
    stati = iter(["ascolto"] * 8 + ["ferma"] * 10)
    ris = microfono.registra_sessione(
        controlla_stato=lambda: next(stati, "ferma"),
        winmm=w_ok,
        orologio=_orologio,
        dormi=lambda _: None,
    )
    assert ris["esito"] == "ok" and ris["secondi"] == 0.5
    assert w_ok.reset_called and w_ok.closed and w_ok.unprepared == microfono.NUM_BUFFER
    with wave.open(io.BytesIO(ris["wav"]), "rb") as wf:
        assert wf.getnchannels() == 1 and wf.getframerate() == 16000 and wf.getsampwidth() == 2

    # 3. Scarto sotto 0,3 s
    w_corto = _WinmmFinto(voce_pcm, giri=2)  # 0.1 s < 0.3 s
    ris_corto = microfono.registra_sessione(
        controlla_stato=lambda: "ferma",
        winmm=w_corto,
        orologio=_orologio,
        dormi=lambda _: None,
    )
    assert ris_corto["esito"] == "scartato" and ris_corto["wav"] == b""

    # 4. Nessun segnale per 1,5 s -> evento 'muto' e risultato 'muto'
    eventi = []
    t_muto = [0.0]

    def _orologio_muto():
        t_muto[0] += 0.6
        return t_muto[0]

    w_muto = _WinmmFinto(silenzio_pcm, giri=8)
    stati_m = iter(["ascolto", "ascolto", "ascolto", "ferma", "ferma"])
    ris_muto = microfono.registra_sessione(
        controlla_stato=lambda: next(stati_m, "ferma"),
        su_evento=lambda k, v: eventi.append(k),
        winmm=w_muto,
        orologio=_orologio_muto,
        dormi=lambda _: None,
    )
    assert "muto" in eventi and ris_muto["esito"] == "muto"


def test_i_buffer_si_leggono_nell_ordine_in_cui_tornano():
    """Se il PC rallenta tornano più buffer insieme: leggerli per indice scambierebbe i pezzi di audio."""
    import itertools

    class _Finto:
        def __init__(self):
            self.coda, self.teste = [], {}
            self.progressivo = itertools.count()

        def waveInOpen(self, h, dev, wfx, cb, ist, flag):
            return 0

        def waveInPrepareHeader(self, h, hdr, n):
            return 0

        def waveInAddBuffer(self, h, hdr, n):
            self.coda.append(hdr._obj)
            return 0

        def waveInStart(self, h):
            return 0

        def waveInReset(self, h):
            return 0

        def waveInUnprepareHeader(self, h, hdr, n):
            return 0

        def waveInClose(self, h):
            return 0

        def riempi(self, quanti):
            for _ in range(quanti):
                hdr = self.coda.pop(0)
                ctypes.memset(hdr.lpData, 0, 1600)
                ctypes.c_uint8.from_address(hdr.lpData).value = next(self.progressivo)
                ctypes.c_uint8.from_address(hdr.lpData + 1).value = 40  # rumore sopra la soglia
                hdr.dwBytesRecorded = 1600
                hdr.dwFlags |= microfono.WHDR_DONE

    lib = _Finto()
    giri = {"n": 0}

    def stato():
        giri["n"] += 1
        return "ferma" if giri["n"] > 12 else "ascolto"

    def dormi(_):
        lib.riempi(3 if giri["n"] <= 12 else 0)  # sempre tre insieme, così si passa dal fondo all'inizio dei buffer

    ora = {"t": 0.0}

    def orologio():
        ora["t"] += 0.05
        return ora["t"]

    esito = microfono.registra_sessione(stato, winmm=lib, orologio=orologio, dormi=dormi)
    assert esito["esito"] == "ok"
    with wave.open(io.BytesIO(esito["wav"])) as w:
        pcm = w.readframes(w.getnframes())
    primi = [pcm[i] for i in range(0, len(pcm), 1600)]
    assert primi == sorted(primi) and len(primi) > 8


def test_appunti_riprova_se_un_altra_app_li_tiene_aperti():
    class _Clip:
        CF_UNICODETEXT = 13
        tentativi = 0

        def OpenClipboard(self):
            self.tentativi += 1
            if self.tentativi < 3:
                raise OSError("occupati")

        def EmptyClipboard(self):
            pass

        def SetClipboardData(self, f, d):
            pass

        def RegisterClipboardFormat(self, n):
            return 49000

        def CloseClipboard(self):
            pass

    clip = _Clip()
    assert scrivi.copia_negli_appunti("x", clip_mod=clip, dormi=lambda s: None) is True
    assert clip.tentativi == 3


def test_la_dettatura_non_esclude_piu_win_v():
    assert scrivi.FORMATI_ESCLUSIONE_APPUNTI == ("CanUploadToCloudClipboard",)


def test_il_testo_scritto_resta_negli_appunti_per_ctrl_v():
    class Clip:
        CF_UNICODETEXT = 13

        def __init__(self):
            self.dati = {13: "vecchio"}

        def OpenClipboard(self):
            pass

        def CloseClipboard(self):
            pass

        def EmptyClipboard(self):
            self.dati = {}

        def RegisterClipboardFormat(self, nome):
            return {"CanUploadToCloudClipboard": 50001}[nome]  # un altro segno vorrebbe dire fuori da Win+V

        def SetClipboardData(self, fmt, valore):
            self.dati[fmt] = valore

    class Lib:
        def GetAsyncKeyState(self, _vk):
            return 0

        def GetForegroundWindow(self):
            return 101

        def SendInput(self, n, _arr, _dim):
            return n

    clip = Clip()
    assert scrivi.scrivi_testo("ciao a tutti", 101, user32=Lib(), clip_mod=clip, dormi=lambda s: None) == "scritto"
    assert clip.dati[13] == "ciao a tutti " and clip.dati[50001] == b"\0\0\0\0"
