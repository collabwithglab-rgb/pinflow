"""La voce nei due sensi: domanda di un agente, risposta a voce, porta locale chiusa a chi non ha il gettone, server MCP."""
import http.client
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from pinflow import collega_agenti, collegamento, domande_agenti, impostazioni, mcp


class _App:
    def __init__(self):
        self.impostazioni = {**impostazioni.predefiniti(), "agente": {**impostazioni.predefiniti()["agente"], "mcp": True}}
        self._sessione, self.scheda_aperta, self.mostrate = None, False, []
        self.voce = SimpleNamespace(parla=lambda t: True)

    def mostra_domanda(self, testo, chi):
        self.scheda_aperta = True
        self.mostrate.append((testo, chi))

    def chiudi_scheda(self):
        self.scheda_aperta = False
        self.su_agente({"fase": "chiusa"})


@pytest.fixture()
def pezzi(tmp_path):
    app, domande = _App(), domande_agenti.Domande()
    domande.collega(app, lambda d: None)
    c = collegamento.Collegamento(app, domande, tmp_path / "c.json")
    c.regola()
    yield app, domande, c
    c.chiudi()


def _chiedi(domande, **k):
    esito = {}
    t = threading.Thread(target=lambda: esito.update(domande.chiedi(k.get("testo", "Procedo?"), "Pi", k.get("attesa", 30))), daemon=True)
    t.start()
    fine = time.monotonic() + 3
    while not domande._attiva and time.monotonic() < fine:
        time.sleep(0.005)
    return t, esito


def test_la_risposta_a_voce_torna_a_chi_ha_chiesto(pezzi):
    app, domande, _ = pezzi
    avvolta = domande.avvolgi(lambda t, c, ev, **k: {"ok": True, "testo": f"{c}:{t}"})
    t, esito = _chiedi(domande)
    assert app.domanda_aperta() and domande_agenti.in_attesa() and app.mostrate == [("Procedo?", "Pi")]
    assert domande.chiedi("Altra?", "Claude", 5) == {"ok": False, "motivo": "occupata"}
    assert avvolta("ciao", "c", None)["testo"] == "c:ciao"  # le domande normali passano oltre
    assert avvolta("Sì, vai", "m", None)["ok"]
    t.join(2)
    assert esito == {"ok": True, "testo": "Sì, vai"} and not app.domanda_aperta() and not domande_agenti.in_attesa()
    assert not avvolta("tardi", "m", None)["ok"]


def test_chiusa_o_scaduta_non_lascia_appeso_nessuno(pezzi):
    app, domande, _ = pezzi
    t, esito = _chiedi(domande)
    app.chiudi_scheda()
    t.join(2)
    assert esito == {"ok": False, "motivo": "chiusa"}


def test_la_scadenza_aspetta_chi_sta_parlando(pezzi, monkeypatch):
    app, domande, _ = pezzi
    ora = [0.0]
    monkeypatch.setattr(domande_agenti, "time", SimpleNamespace(monotonic=lambda: ora[0]))
    app._sessione = {"stato": "ascolto"}
    t, esito = _chiedi_senza_orologio(domande)
    ora[0] = 100.0
    t.join(0.6)
    assert t.is_alive()  # il tempo è finito ma sta parlando
    app._sessione = None
    t.join(2)
    assert esito == {"ok": False, "motivo": "scaduta"} and not app.scheda_aperta


def _chiedi_senza_orologio(domande):
    esito, partita = {}, threading.Event()
    mostra = domande.app.mostra_domanda
    domande.app.mostra_domanda = lambda *a: (mostra(*a), partita.set())
    t = threading.Thread(target=lambda: esito.update(domande.chiedi("?", "Pi", 5)), daemon=True)
    t.start()
    assert partita.wait(2)
    time.sleep(0.05)
    return t, esito


def _posta(c, rotta, corpo=b"{}", **altre):
    porta = c.srv.server_address[1]
    h = {"Authorization": f"Bearer {c.gettone}", "Host": f"127.0.0.1:{porta}", **altre}
    con = http.client.HTTPConnection("127.0.0.1", porta, timeout=5)
    con.request("POST", rotta, body=corpo, headers=h)
    r = con.getresponse()
    esito = r.status, json.loads(r.read())
    con.close()
    return esito


def test_porta_chiusa_senza_gettone_o_da_una_pagina_web(pezzi):
    _, _, c = pezzi
    assert _posta(c, "/stato")[1]["ok"]
    for guasto in ({"Authorization": "Bearer x"}, {"Authorization": ""}, {"Host": "sito.example"}, {"Origin": "https://sito.example"}):
        assert _posta(c, "/stato", **guasto)[0] == 403
    assert _posta(c, "/altro")[0] == 404 and _posta(c, "/stato", b"{rotto")[0] == 400


def test_spento_nelle_impostazioni_la_porta_non_esiste(pezzi):
    app, _, c = pezzi
    assert c.srv.server_address[0] == "127.0.0.1" and json.loads(c.file.read_text())["gettone"] == c.gettone
    app.impostazioni["agente"]["mcp"] = False
    c.regola()
    assert c.srv is None and not c.file.exists()
    assert impostazioni.predefiniti()["agente"]["mcp"] is False  # di base nessuna porta


def test_trascrivere_un_file(tmp_path, monkeypatch):
    f = tmp_path / "voce.mp3"
    f.write_bytes(b"x")
    assert collegamento.trascrivi_file(str(tmp_path / "manca"), "it", [])["motivo"] == "file non trovato"
    monkeypatch.setattr(collegamento.motore, "modello_pronto", lambda: True)
    lanciati = []
    monkeypatch.setattr(collegamento.subprocess, "run", lambda cmd, **k: lanciati.append(cmd))
    giri = [{"segmenti": [{"i": 0, "f": 1, "t": "uno"}], "fine_s": 100.0, "finito": False}, {"segmenti": [{"i": 0, "f": 1, "t": "due"}], "fine_s": 130.0, "finito": True}]
    monkeypatch.setattr(collegamento.motore, "pezzo", lambda *a: giri.pop(0))
    assert collegamento.trascrivi_file(str(f), "it", []) == {"ok": True, "testo": "uno due"}
    assert lanciati[0][lanciati[0].index("-i") + 1] == str(f.resolve())  # percorso intero: mai scambiato per un'opzione


# ---- MCP ----
def _strumento(nome, app=None, **a):
    r = mcp.rispondi({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": nome, "arguments": a}}, app or (lambda *x: {"ok": True}))["result"]
    return r["content"][0]["text"], r["isError"]


def test_mcp_domanda_e_motivi():
    viste = []
    assert _strumento("ask_by_voice", lambda *a: viste.append(a) or {"ok": True, "testo": "Sì"}, question="Procedo?", asker="Pi", timeout_seconds=99999) == ("Sì", False)
    assert viste[0] == ("/domanda", {"domanda": "Procedo?", "chi": "Pi", "attesa_s": 600}, 720)
    testo, errore = _strumento("ask_by_voice", lambda *a: {"ok": False, "motivo": "chiusa"}, question="?")
    assert errore and "without answering" in testo

    def spenta(*a):
        raise ConnectionRefusedError
    assert _strumento("speak", spenta, text="ciao") == (mcp.SPENTA, True) and _strumento("boh")[1]


def test_mcp_vault_chiuso_di_base(tmp_path, monkeypatch):
    (tmp_path / "Nota.md").write_text("volo a Lisbona", encoding="utf-8")
    imp = {**impostazioni.predefiniti(), "vault": str(tmp_path)}
    monkeypatch.setattr(impostazioni, "carica", lambda: imp)
    assert _strumento("vault_search", query="volo") == (mcp.VAULT_CHIUSO, True) and _strumento("vault_read", note="Nota.md")[1]
    imp["agente"] = {**imp["agente"], "vault": True}
    assert "Nota.md" in _strumento("vault_search", query="volo")[0] and _strumento("vault_read", note="Nota.md") == ("volo a Lisbona", False)


def test_mcp_vero_su_stdio():
    righe = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, {"jsonrpc": "2.0", "method": "notifications/initialized"},
             {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, {"jsonrpc": "2.0", "id": 3, "method": "boh"}]
    r = subprocess.run([sys.executable, "-m", "pinflow", "mcp"], input="non json\n" + "".join(json.dumps(x) + "\n" for x in righe), capture_output=True, text=True,
                       encoding="utf-8", timeout=30, cwd=Path(__file__).parents[1])
    esiti = {d["id"]: d for d in map(json.loads, r.stdout.splitlines())}  # su stdout solo JSON
    assert set(esiti) == {1, 2, 3} and esiti[1]["result"]["serverInfo"]["name"] == "pinflow" and "error" in esiti[3]
    assert [t["name"] for t in esiti[2]["result"]["tools"]] == ["ask_by_voice", "speak", "transcribe_file", "vault_search", "vault_read"]


def test_collega_usa_il_comando_ufficiale(monkeypatch):
    monkeypatch.setattr(collega_agenti.agente_cli, "trova", lambda c: {"c": "claude.exe", "p": None}[c])
    fatti = []
    r = collega_agenti.collega("claude", lambda cmd, **k: fatti.append(cmd) or SimpleNamespace(returncode=0))
    assert r["ok"] and fatti[-1][:7] == ["claude.exe", "mcp", "add", "--scope", "user", "pinflow", "--"] and fatti[-1][-3:] == ["-m", "pinflow", "mcp"]
    assert not collega_agenti.collega("pi")["ok"] and json.loads(collega_agenti.collega("altri")["config"])["mcpServers"]["pinflow"]["args"][-1] == "mcp"
