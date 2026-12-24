"""Claude Code e Pi: eventi, conversazione che continua, permessi, chiusura. Mai i programmi veri."""
import io
import json

import pytest

from pinflow import agente, agente_cli, impostazioni

CLAUDE = [{"type": "system", "subtype": "init", "session_id": "s1"},
          {"type": "assistant", "session_id": "s1", "message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": "C:\\a\\nota.md"}}],
                                                                "usage": {"input_tokens": 1000, "output_tokens": 50}}},
          {"type": "result", "subtype": "success", "session_id": "s1", "result": "Fatto.", "modelUsage": {"claude-sonnet-5": {"contextWindow": 10500}}}]
PI = [{"type": "session", "id": "p1"}, {"type": "message_end", "message": {"role": "user", "content": [{"type": "text", "text": "domanda"}]}},
      {"type": "message_end", "message": {"role": "assistant", "content": [{"type": "toolCall", "name": "grep", "arguments": {"pattern": "volo"}}], "stopReason": "toolUse"}},
      {"type": "message_end", "message": {"role": "assistant", "model": "casa/qualcosa", "content": [{"type": "text", "text": "Eccolo."}], "usage": {"totalTokens": 77},
                                          "stopReason": "stop"}}]


class _Proc:
    def wait(self):
        return self.codice

    def poll(self):
        return self.codice


class _Stdin(io.BytesIO):
    scritto = b""

    def close(self):
        if not self.closed:
            self.scritto = self.getvalue()
        super().close()


@pytest.fixture()
def lancia(monkeypatch):
    chiamate, ag = [], {**impostazioni.predefiniti()["agente"]}
    monkeypatch.setattr(agente_cli.impostazioni, "carica", lambda: {"agente": ag})
    agente_cli._sessioni.clear()

    def prepara(*giri):
        coda = list(giri)

        def popen(cmd, **k):
            eventi, codice = coda.pop(0)
            p = _Proc()
            p.stdin, p.codice, p.pid = _Stdin(), codice, 0
            p.stdout = io.BytesIO(b"rumore\n" + b"".join(json.dumps(e).encode() + b"\n" for e in eventi))
            chiamate.append((cmd, p, k))
            return p
        return popen
    yield prepara, chiamate, ag
    agente_cli._sessioni.clear()


def test_claude_risponde_e_la_conversazione_continua(lancia, monkeypatch):
    prepara, chiamate, _ = lancia
    monkeypatch.setenv("CLAUDECODE", "1")
    popen, passi = prepara((CLAUDE, 0), (CLAUDE, 0)), []
    r = agente_cli.chiedi("ciao; rm -rf /", "c", passi.append, popen, "claude")
    assert r == {"ok": True, "testo": "Fatto.", "piede": {"token": 1050, "modello": "sonnet-5", "conv": 10}}
    assert passi == [{"fase": "passo", "nome": "Read", "dettaglio": "nota.md"}]
    cmd, p, k = chiamate[0]
    assert p.stdin.scritto == b"ciao; rm -rf /" and not any("rm -rf" in x for x in cmd)  # la domanda mai sulla riga di comando
    assert "CLAUDECODE" not in k["env"] and "--resume" not in cmd and "--disallowedTools" in cmd
    agente_cli.chiedi("e poi?", "c", passi.append, popen, "claude")
    assert chiamate[1][0][-2:] == ["--resume", "s1"]


def test_pi_legge_i_messaggi_e_di_base_ha_solo_strumenti_di_lettura(lancia):
    prepara, chiamate, ag = lancia
    passi = []
    r = agente_cli.chiedi("cerca", "p", passi.append, prepara((PI, 0)), "pi")
    assert r == {"ok": True, "testo": "Eccolo.", "piede": {"modello": "qualcosa", "token": 77}} and passi[0]["dettaglio"] == "volo"
    assert chiamate[0][0][-2:] == ["--tools", "read,grep,find,ls"]
    ag["agire"] = True
    assert "--tools" not in agente_cli.comando("p", "pi", ag, None) and "acceptEdits" in agente_cli.comando("c", "claude", ag, None)


def test_vault_a_claude_solo_se_concesso(lancia):
    ag = lancia[2]
    assert "--allowedTools" not in agente_cli.comando("c", "claude", ag, None)
    ag["vault"] = True
    assert agente_cli.STRUMENTI_VAULT in agente_cli.comando("c", "claude", ag, None)


def test_conversazione_persa_ne_apre_una_nuova_e_new_la_dimentica(lancia):
    prepara, chiamate, _ = lancia
    popen = prepara((CLAUDE, 0), ([], 1), (CLAUDE, 0), (CLAUDE, 0))
    for _ in range(2):
        assert agente_cli.chiedi("x", "c", lambda d: None, popen, "claude")["ok"]
    assert ["--resume" in c[0] for c in chiamate] == [False, True, False]
    assert agente.comando("new", "c")["ok"] and not agente.comando("altro", "c")["ok"]
    agente_cli.chiedi("x", "c", lambda d: None, popen, "claude")
    assert "--resume" not in chiamate[-1][0]


def test_errori_detti_chiari(lancia, monkeypatch):
    prepara, _, _ = lancia
    monkeypatch.setattr(agente_cli.shutil, "which", lambda n: None)
    assert agente_cli.chiedi("x", "p", lambda d: None)["errore"] == "Pi non è installato"
    giu = [{"type": "message_end", "message": {"role": "assistant", "content": [], "stopReason": "error", "errorMessage": "Connection error.: (ECONNREFUSED)"}}]
    assert agente_cli.chiedi("x", "p", lambda d: None, prepara((giu, 0)), "pi")["errore"] == "Pi non raggiunge il suo modello"
    guasto = [{"type": "result", "subtype": "success", "is_error": True, "result": "Not logged in"}]
    assert agente_cli.chiedi("x", "c", lambda d: None, prepara((guasto, 1)), "claude") == {"ok": False, "errore": "Not logged in"}
