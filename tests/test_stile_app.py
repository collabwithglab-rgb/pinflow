"""stile per app. Nessuna finestra vera, nessuna rete, nessun file fuori da tmp_path."""
import pytest

from pinflow import correzione, nuvola, stile_app
from tests.test_app import _app
from tests.test_comandi_voce import _detta


@pytest.fixture(autouse=True)
def _pulito():
    stile_app._viste.clear()
    yield
    stile_app._viste.clear()


@pytest.mark.parametrize("exe,titolo,classe,atteso", [
    ("whatsapp.exe", "WhatsApp", "", "chat"),
    ("Telegram.exe", "", "", "chat"),
    ("outlook.exe", "", "", "mail"),
    ("code.exe", "file.py - Visual Studio Code", "", "codice"),
    ("claude.exe", "Claude", "", "appunti"),
    ("winword.exe", "Documento", "", "appunti"),
    ("chrome.exe", "Inbox - Gmail - Google Chrome", "", "mail"),
    ("msedge.exe", "WhatsApp Web", "", "chat"),
    ("chrome.exe", "Wikipedia", "", "appunti"),
    ("applicationframehost.exe", "WhatsApp", "", "chat"),
    ("notepad.exe", "Telegram", "", "appunti"),  # il titolo conta solo per browser e Store
    ("sconosciuto.exe", "", "ConsoleWindowClass", "codice"),
    ("", "", "", "appunti"),
])
def test_scegli_automatico(exe, titolo, classe, atteso):
    assert stile_app.scegli(exe, titolo, classe, None) == atteso


def test_la_scelta_dell_utente_vince_su_tutto():
    mappa = {"whatsapp.exe": "mail", "chrome.exe": "codice", "x.exe": "inventato"}
    assert stile_app.scegli("WhatsApp.exe", "WhatsApp", "", mappa) == "mail"
    assert stile_app.scegli("chrome.exe", "Gmail", "", mappa) == "codice"
    assert stile_app.scegli("x.exe", "", "", mappa) == "appunti"  # stile non valido: ignorato
    assert stile_app.scegli("cmd.exe", "", "ConsoleWindowClass", {"cmd.exe": "chat"}) == "chat"


@pytest.mark.parametrize("testo,stile,atteso", [
    ("Ci vediamo alle sei.", "chat", "Ci vediamo alle sei"),
    ("Ci vediamo alle sei. Ok.", "chat", "Ci vediamo alle sei. Ok"),
    ("Ci vediamo alle sei...", "chat", "Ci vediamo alle sei..."),
    ("Ci vediamo alle sei…", "chat", "Ci vediamo alle sei…"),
    ("Dove sei?", "chat", "Dove sei?"),
    ("Evviva!", "chat", "Evviva!"),
    (".", "chat", "."),
    ("Ci vediamo alle sei.", "mail", "Ci vediamo alle sei."),
    ("Ci vediamo alle sei.", "appunti", "Ci vediamo alle sei."),
    ("ls -la.", "codice", "ls -la."),
])
def test_rifinisci(testo, stile, atteso):
    assert stile_app.rifinisci(testo, stile) == atteso


def test_per_lavoro_ricorda_dodici_app_e_rispetta_gli_interruttori(monkeypatch):
    monkeypatch.setattr(stile_app, "finestra", lambda h: (f"app{h}.exe", "", ""))
    assert stile_app.per_lavoro(0, {}) == ("appunti", "")
    assert stile_app.per_lavoro(5, {"stili_app": False}) == ("appunti", "app5.exe")
    assert stile_app.viste({}) == []  # spento: niente da ricordare
    for h in range(1, 16):
        stile_app.per_lavoro(h, {"stili_app": True})
    nomi = [v["app"] for v in stile_app.viste({})]
    assert len(nomi) == 12 and nomi[0] == "app15.exe" and "app3.exe" not in nomi
    monkeypatch.setattr(stile_app, "finestra", lambda h: ("whatsapp.exe", "", ""))
    assert stile_app.per_lavoro(9, {"stili_app": True, "stili_per_app": {"whatsapp.exe": "codice"}}) == ("codice", "whatsapp.exe")


def test_viste_per_il_pannello(monkeypatch):
    monkeypatch.setattr(stile_app, "finestra", lambda h: ("whatsapp.exe", "", ""))
    stile_app.per_lavoro(1, {})
    v = stile_app.viste({"whatsapp.exe": "mail", "slack.exe": "codice", "z.exe": "no"})
    assert v[0] == {"app": "whatsapp.exe", "stile": "mail", "automatico": "chat", "scelto": True}
    assert {"app": "slack.exe", "stile": "codice", "automatico": "chat", "scelto": True} in v
    assert all(x["app"] != "z.exe" for x in v)


def test_finestra_ignota_non_alza():
    assert stile_app.finestra(0) == ("", "", "")
    stile_app.finestra(1)  # un handle finto: nessuna eccezione


def _messaggi_di_oggi(testo, diz=()):  # copia fedele del comportamento prima di W6
    voci = [str(v.get("scrivi") or v.get("dico") or "").strip() for v in diz]
    sistema = correzione.PROMPT + (" Lascia esattamente così queste parole: " + ", ".join(voci) + "." if voci else "")
    return [{"role": "system", "content": sistema}, {"role": "user", "content": testo}]


def test_appunti_resta_identico_a_oggi():
    diz = [{"dico": "Kubernetes", "scrivi": "Kubernetes"}]
    assert correzione._messaggi("ciao a tutti", diz) == _messaggi_di_oggi("ciao a tutti", diz)
    assert correzione._messaggi("ciao a tutti", diz, "appunti") == _messaggi_di_oggi("ciao a tutti", diz)


def test_chat_e_mail_aggiungono_una_frase():
    base = correzione._messaggi("ciao a tutti", ())[0]["content"]
    chat = correzione._messaggi("ciao a tutti", (), "chat")[0]["content"]
    mail = correzione._messaggi("ciao a tutti", (), "mail")[0]["content"]
    assert chat.startswith(base) and "punto" in chat and chat != base
    assert mail.startswith(base) and "cortese" in mail and mail != chat


def test_codice_non_chiama_la_rete():
    def opener(*a, **k):
        raise AssertionError("rete usata")
    assert correzione.correggi("uno due tre quattro", opener=opener, stile="codice") == ("uno due tre quattro", None)
    assert nuvola.Nuvola().correggi("uno due tre", {"correzione": True}, False, stile="codice") == ("uno due tre", None)


def test_stile_arriva_al_modello(monkeypatch):
    visti = []

    def finto(testo, dizionario, privato, file_env, opener, stile="appunti", lingua="it"):
        visti.append(stile)
        return "Ciao a tutti.", "groq"
    monkeypatch.setattr(correzione, "_prova", finto)
    correzione.correggi("ciao a tutti", stile="chat")
    correzione.correggi("ciao a tutti")
    assert visti == ["chat", "appunti"]


class _N:
    def __init__(self):
        self.visti = []

    def audio(self, *a):
        return None

    def nota_locale(self, *a):
        pass

    def correggi(self, testo, imp, privato, stile="appunti"):
        self.visti.append(stile)
        return testo + " ok.", (testo, testo + " ok.")


def test_elabora_chat_toglie_il_punto_e_annota_la_cronologia(tmp_path, monkeypatch):
    monkeypatch.setattr(stile_app, "finestra", lambda h: ("whatsapp.exe", "", ""))
    scritti = []
    a = _app(tmp_path, lambda *x: "ci vediamo alle sei", fn_scrivi=lambda t, h: scritti.append(t) or "scritto")
    a._nuvola = n = _N()
    _detta(a)
    a.chiudi()
    assert n.visti == ["chat"] and scritti == ["Ci vediamo alle sei ok"]
    voce = a.dettature[0]
    assert voce["stile"] == "chat" and voce["app"] == "whatsapp.exe" and voce["testo"] == "Ci vediamo alle sei ok"
    assert a.ultima_dettatura["finale"] == "Ci vediamo alle sei ok"  # annulla lavora sul testo davvero scritto


def test_elabora_codice_non_corregge_ma_scrive(tmp_path, monkeypatch):
    monkeypatch.setattr(stile_app, "finestra", lambda h: ("windowsterminal.exe", "", ""))
    scritti = []
    a = _app(tmp_path, lambda *x: "git status del progetto", fn_scrivi=lambda t, h: scritti.append(t) or "scritto")
    a._nuvola = n = _N()
    _detta(a)
    a.chiudi()
    assert n.visti == ["codice"] and a.dettature[0]["stile"] == "codice"


def test_elabora_stili_spenti_e_punto_di_chat_anche_senza_ai(tmp_path, monkeypatch):
    monkeypatch.setattr(stile_app, "finestra", lambda h: ("whatsapp.exe", "", ""))
    scritti = []
    a = _app(tmp_path, lambda *x: "ci vediamo alle sei.", fn_scrivi=lambda t, h: scritti.append(t) or "scritto")
    a.aggiorna_impostazioni({"stili_app": False})
    _detta(a)
    a.aggiorna_impostazioni({"stili_app": True})
    _detta(a)  # senza _nuvola: la regola del punto vale lo stesso
    a.chiudi()
    assert scritti[0].rstrip().endswith(".") and not scritti[1].rstrip().endswith(".")
