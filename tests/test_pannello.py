"""pannello: token monouso, cookie, Host, API, nessuna risorsa esterna; menu dell'icona."""
import http.client
import json
import re
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from pinflow import collegamenti as cl
from pinflow import pannello as pn
from pinflow import vassoio
from pinflow.tasto import Tasto


@pytest.fixture()
def aperto(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(pn, "vram", lambda *a: {"ok": False})
    monkeypatch.setattr(pn.locale_ai, "acceso", lambda: False)
    salvate: list = []
    app = SimpleNamespace(
        impostazioni={"tasto": [0xA2, 0xA4], "modo": "entrambi", "avvio": True},
        stato="off", ultimo_audio=None, rms=0.2, file_statistiche=tmp_path / "s.json",
        dettature=[{"testo": "ciao", "quando": 1.0}],
        tasto=Tasto(),
        pausa_tasti=False,
        _fn_stato_motore=lambda: {"caldo": True, "dove": "cuda/float16"},
        riprova=lambda da_pannello=False: da_pannello,
        copia=lambda i: i == 0,
        prova_microfono=lambda a: salvate.append(("mic", a)),
    )

    def aggiorna(d):
        salvate.append(d)
        app.impostazioni = {**app.impostazioni, **d}
        return app.impostazioni

    app.aggiorna_impostazioni = aggiorna
    comandi: list = []
    p = pn.Pannello(app, percorso_edge=tmp_path / "edge.exe", popen=lambda a, **k: comandi.append(a),
                    fn_avvio=lambda v: salvate.append(("avvio", v)) or False)
    p.apri()
    yield p, comandi, salvate
    p.chiudi()


def _chiedi(p, metodo, via, corpo=None, intestazioni=None):
    porta = p.srv.server_address[1]
    c = http.client.HTTPConnection("127.0.0.1", porta, timeout=5)
    c.request(metodo, via, body=json.dumps(corpo) if corpo is not None else None, headers=intestazioni or {})
    r = c.getresponse()
    dati = r.read()
    c.close()
    return r, dati


def _entra(p, comandi):
    url = next(x for x in comandi[0] if x.startswith("--app=")).removeprefix("--app=")
    via = url[url.index("/?t="):]
    r, _ = _chiedi(p, "GET", via)
    assert r.status == 302 and r.getheader("Location") == "/app"
    cookie = r.getheader("Set-Cookie")
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    return via, {"Cookie": cookie.split(";")[0]}


def test_token_monouso_e_cookie(aperto):
    p, comandi, _ = aperto
    via, biscotto = _entra(p, comandi)
    assert _chiedi(p, "GET", via)[0].status == 403  # la seconda volta non vale più
    assert _chiedi(p, "GET", "/stato")[0].status == 403
    assert _chiedi(p, "GET", "/stato", intestazioni={"Cookie": "sessione=sbagliata"})[0].status == 403
    assert _chiedi(p, "POST", "/copia", {"indice": 0})[0].status == 403
    assert _chiedi(p, "GET", "/app", intestazioni=biscotto)[0].status == 200


def test_host_sbagliato_rifiutato(aperto):
    p, comandi, _ = aperto
    _, biscotto = _entra(p, comandi)
    r, _ = _chiedi(p, "GET", "/stato", intestazioni={**biscotto, "Host": "cattivo.example:80"})
    assert r.status == 403


def test_api_e_impostazioni(aperto):
    p, comandi, salvate = aperto
    _, h = _entra(p, comandi)
    r, d = _chiedi(p, "GET", "/stato", intestazioni=h)
    assert r.status == 200 and json.loads(d)["motore"]["caldo"] is True
    assert json.loads(_chiedi(p, "GET", "/dettature", intestazioni=h)[1])[0]["testo"] == "ciao"
    assert json.loads(_chiedi(p, "POST", "/impostazioni", {"lingua": "en"}, h)[1])["lingua"] == "en"
    assert salvate[-1] == {"lingua": "en"}
    assert json.loads(_chiedi(p, "POST", "/copia", {"indice": 0}, h)[1])["ok"] is True
    assert json.loads(_chiedi(p, "POST", "/riprova", {}, h)[1])["ok"] is True
    _chiedi(p, "POST", "/microfono", {"accendi": True}, h)
    assert ("mic", True) in salvate
    assert json.loads(_chiedi(p, "GET", "/livello", intestazioni=h)[1])["rms"] == 0.2
    _chiedi(p, "POST", "/cattura", {"attiva": True}, h)
    assert p.app.pausa_tasti is True
    _chiedi(p, "POST", "/cattura", {"attiva": False}, h)
    assert p.app.pausa_tasti is False


def test_interruttore_avvio_mostra_lo_stato_vero(aperto):
    p, comandi, salvate = aperto
    _, h = _entra(p, comandi)
    r = json.loads(_chiedi(p, "POST", "/impostazioni", {"avvio": False}, h)[1])
    assert ("avvio", False) in salvate and r["avvio"] is False


class _CollegamentoFinto:
    def Save(self):
        self.salvato = True


class _ShellFinta:
    def __init__(self, base):
        self.base, self.creati = base, []
        self.SpecialFolders = lambda nome: str(base / nome)

    def CreateShortcut(self, percorso):
        c = _CollegamentoFinto()
        self.creati.append((percorso, c))
        Path(percorso).parent.mkdir(parents=True, exist_ok=True)
        Path(percorso).write_text("lnk")
        return c


def test_collegamenti_desktop_e_avvio(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "ICONA", tmp_path / "x.ico")
    (tmp_path / "x.ico").write_bytes(b"ico")
    sh = _ShellFinta(tmp_path)
    assert cl.avvio_attivo(sh) is False
    assert cl.imposta_avvio(True, sh) is True
    per, c = sh.creati[-1]
    assert per.endswith("PinFlow.lnk") and "Startup" in per and "--apri" not in c.Arguments  # al login in silenzio
    assert "avvia.py" in c.Arguments and c.TargetPath.endswith("pythonw.exe") and c.salvato
    assert cl.imposta_avvio(False, sh) is False
    d = cl.crea_desktop(sh)
    assert d.exists() and "--apri" in sh.creati[-1][1].Arguments  # dal desktop apre anche la dashboard


def test_ico_valido_con_256():
    ico = cl.ico_da_png([(16, b"AA"), (256, b"BBB")])
    assert ico[:6] == bytes([0, 0, 1, 0, 2, 0])
    assert ico[6] == 16 and ico[22] == 0  # 0 vuol dire 256
    assert ico[-3:] == b"BBB" and ico[-5:-3] == b"AA"


def test_pagina_senza_risorse_esterne_e_senza_testo_in_html():
    cartella = Path(pn.__file__).parent
    for nome in ("pannello.html", "pannello.css", "pannello.js"):
        testo = re.sub(r"<a [^>]*>", "", (cartella / nome).read_text(encoding="utf-8"))  # un link si apre solo se lo tocchi
        esterni = re.findall(r"""(?:src|href)=["']https?://|url\(["']?https?://|fetch\(["']https?://|@import""", testo)
        assert esterni == [], nome
    js = (cartella / "pannello.js").read_text(encoding="utf-8")
    assert "d.testo" in js and ".el').textContent=d.testo" in js  # il testo dettato mai come HTML


def test_menu_dell_icona():
    assert vassoio.voci_menu(True)[1][1] == "Spegni la dettatura"
    assert vassoio.voci_menu(False)[1][1] == "Accendi la dettatura"
    assert vassoio.voci_menu(True)[-1] == (vassoio.ID_ESCI, "Esci")


def _nota_finta(cartella: Path, nome: str = "2026-11-04 10.25 WhatsApp.md") -> Path:
    n = cartella / nome
    n.write_text('---\ntipo: trascritto chiamata\napp: WhatsApp\ndata: 2026-11-04\nora: "10:25"\ndurata: "03:33"\n---\n\n'
                 "# Chiamata\n\n**[00:01] Tu:** uno due tre\n\n**[00:05] Altri:** SEGRETO quattro\n", encoding="utf-8")
    return n


def test_elenco_dei_trascritti_senza_il_testo(tmp_path: Path):
    from pinflow import chiamate_elenco as ce

    _nota_finta(tmp_path)
    _nota_finta(tmp_path, "2026-11-05 09.00 WhatsApp.md")
    (tmp_path / "altro.md").write_text("non è un trascritto", encoding="utf-8")
    lista = ce.elenco(tmp_path)
    assert [x["nome"][:10] for x in lista] == ["2026-11-05", "2026-11-04"]  # il più recente prima
    assert lista[0] == {"nome": "2026-11-05 09.00 WhatsApp.md", "app": "WhatsApp", "data": "2026-11-04", "ora": "10:25",
                        "durata": "03:33", "tu": 3, "altri": 2}
    assert "SEGRETO" not in json.dumps(lista)
    assert ce.elenco(tmp_path / "manca") == []


def test_apri_solo_trascritti_della_cartella(tmp_path: Path):
    from pinflow import chiamate_elenco as ce

    n = _nota_finta(tmp_path)
    (tmp_path.parent / "fuori.md").write_text("x", encoding="utf-8")
    aperte: list = []
    fn = lambda p: aperte.append(p) or True  # noqa: E731
    assert ce.apri(n.name, tmp_path, fn) and aperte == [n]
    for cattivo in ("../fuori.md", "..\\fuori.md", "manca.md", "C:\\x.md", "a.txt", None, 3):
        assert not ce.apri(cattivo, tmp_path, fn), cattivo
    assert aperte == [n]


def test_pagina_mostra_i_trascritti_come_testo():
    cartella = Path(pn.__file__).parent
    assert 'id="calls"' in (cartella / "pannello.html").read_text(encoding="utf-8")
    js = (cartella / "pannello.js").read_text(encoding="utf-8")
    assert "'/trascritti'" in js and ".el').textContent=t.app" in js and "t.testo" not in js


def test_guardia_si_sveglia_subito_su_chiudi_e_chiude_a_battito_scaduto(tmp_path: Path, monkeypatch):
    class _EventoRapido(threading.Event):
        def wait(self, timeout=None):
            return super().wait(min(timeout, 0.02) if timeout is not None else None)

    monkeypatch.setattr(pn, "vram", lambda *a: {"ok": False})
    monkeypatch.setattr(pn.locale_ai, "acceso", lambda: False)
    monkeypatch.setattr(pn, "threading", SimpleNamespace(Lock=threading.Lock, Thread=threading.Thread, Event=_EventoRapido))
    app = SimpleNamespace(impostazioni={}, stato="off", ultimo_audio=None, rms=0.0, file_statistiche=tmp_path / "s.json",
                          _fn_stato_motore=lambda: {}, prova_microfono=lambda a: None, pausa_tasti=False)
    p = pn.Pannello(app, percorso_edge=tmp_path / "edge.exe", popen=lambda *a, **k: None)
    p.apri()
    try:
        filo = next(t for t in threading.enumerate() if t.name == "pinflow-battito" and t.is_alive())
        time.sleep(0.06)
        assert p.srv is not None and filo.is_alive()
        p.ultimo_battito = time.monotonic() - pn.BATTITO_MAX_S - 1
        fine = time.monotonic() + 2.0
        while p.srv is not None and time.monotonic() < fine:
            time.sleep(0.01)
        assert p.srv is None
        filo.join(0.3)
        assert not filo.is_alive()
    finally:
        p.chiudi()


def test_guardia_si_sveglia_da_chiudi_con_l_evento_vero(tmp_path: Path, monkeypatch):
    """Evento vero (attese non accorciate): solo `ferma.set()` in `chiudi` fa finire il filo entro 0,5 s."""
    monkeypatch.setattr(pn, "vram", lambda *a: {"ok": False})
    monkeypatch.setattr(pn.locale_ai, "acceso", lambda: False)
    app = SimpleNamespace(impostazioni={}, stato="off", ultimo_audio=None, rms=0.0, file_statistiche=tmp_path / "s.json",
                          _fn_stato_motore=lambda: {}, prova_microfono=lambda a: None, pausa_tasti=False)
    p = pn.Pannello(app, percorso_edge=tmp_path / "edge.exe", popen=lambda *a, **k: None)
    p.apri()
    try:
        filo = next(t for t in threading.enumerate() if t.name == "pinflow-battito" and t.is_alive())
        time.sleep(0.1)
        assert filo.is_alive()
        p.chiudi()
        filo.join(0.5)
        assert not filo.is_alive()
    finally:
        p.chiudi()


def test_ricaricare_la_pagina_non_chiude_la_finestra(aperto, monkeypatch):
    monkeypatch.setattr(pn, "RITORNO_S", 0.3)
    p, comandi, _ = aperto
    srv, (_via, cookie) = p.srv, _entra(p, comandi)
    _chiedi(p, "POST", "/chiudi", {}, cookie)
    _chiedi(p, "GET", "/app", None, cookie)  # la pagina è tornata
    time.sleep(0.6)
    assert p.srv is srv
    _chiedi(p, "POST", "/chiudi", {}, cookie)
    time.sleep(0.6)
    assert p.srv is None


def test_riaprire_subito_dopo_la_chiusura_apre_una_finestra_nuova(aperto):
    p, comandi, _ = aperto
    srv, (_via, cookie) = p.srv, _entra(p, comandi)
    _chiedi(p, "POST", "/chiudi", {}, cookie)
    p.apri()
    assert p.srv is not srv and len(comandi) == 2
