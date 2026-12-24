"""Il vault: si cerca e si legge, mai fuori dalla cartella, mai le note dei segreti."""
import json

import pytest

from pinflow import impostazioni, locale_ai, vault


@pytest.fixture()
def casa(tmp_path, monkeypatch):
    v = tmp_path / "vault"
    for nome, testo in {"Viaggi/Lisbona.md": "Volo il 3 maggio.\nAlbergo in centro.", "Spesa.md": "pane, volo pindarico", "Cassaforte/banca.md": "pin 1234 volo",
                        "Password wifi.md": "volo segreto", ".obsidian/nota.md": "volo", "immagine.png": "volo"}.items():
        f = v / nome
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(testo, encoding="utf-8")
    (tmp_path / "fuori.md").write_text("volo fuori", encoding="utf-8")
    monkeypatch.setattr(vault.impostazioni, "carica", lambda: {**impostazioni.predefiniti(), "vault": str(v)})
    return v


def test_cerca_solo_le_note_ammesse_e_il_titolo_pesa_di_piu(casa):
    assert vault.conta() == 2
    assert {r["nota"] for r in vault.cerca("volo")} == {"Viaggi/Lisbona.md", "Spesa.md"}
    assert vault.cerca("volo Lisbona")[0] == {"nota": "Viaggi/Lisbona.md", "righe": ["Volo il 3 maggio."]}
    assert vault.cerca("") == [] and vault.cerca("inesistente") == []


@pytest.mark.parametrize("nota", ["../fuori.md", "Cassaforte/banca.md", "Password wifi.md", ".obsidian/nota.md", "immagine.png", "manca.md", "", "C:/Windows/win.ini"])
def test_non_legge_fuori_ne_i_segreti(casa, nota):
    r = vault.leggi(nota)
    assert not r["ok"] and "testo" not in r


def test_legge_una_nota_e_dice_se_l_ha_tagliata(casa):
    assert vault.leggi("Viaggi/Lisbona.md")["testo"].startswith("Volo il 3")
    (casa / "Lunga.md").write_text("a" * 50_000, encoding="utf-8")
    r = vault.leggi("Lunga.md")
    assert r["tagliata"] and len(r["testo"]) == vault.MASSIMO_NOTA


def test_senza_vault_le_note_vanno_in_documenti(monkeypatch):
    monkeypatch.setattr(vault.impostazioni, "carica", impostazioni.predefiniti)
    assert vault.radice() is None and vault.conta() == -1 and vault.cerca("volo") == []
    assert vault.cartella_note("Chiamate").parts[-3:] == ("Documents", "PinFlow", "Chiamate")


def test_il_motore_locale_cerca_legge_e_ricorda(casa, monkeypatch):
    locale_ai.dimentica()
    monkeypatch.setattr(locale_ai, "modello", lambda: "casa/modello-7b")
    def chiama(nome, **a):
        return {"choices": [{"message": {"content": "", "tool_calls": [{"id": "1", "function": {"name": nome, "arguments": json.dumps(a)}}]}}]}
    risposte = [chiama("cerca_note", parole="Lisbona"), chiama("leggi_nota", nota="Viaggi/Lisbona.md"),
                {"choices": [{"message": {"content": "<think>uhm</think>Il 3 maggio."}}], "usage": {"completion_tokens": 9}}, {"choices": [{"message": {"content": "Prego."}}]}]
    corpi, passi = [], []

    def posta(url, corpo, tempo):
        corpi.append(json.loads(json.dumps(corpo)))
        return risposte.pop(0)
    r = locale_ai.chiedi("Quando parto?", passi.append, posta)
    assert r["ok"] and r["testo"] == "Il 3 maggio." and r["piede"]["modello"] == "modello-7b"
    assert [(p["nome"], p["dettaglio"]) for p in passi] == [("Cerco nelle note", "Lisbona"), ("Leggo", "Lisbona.md")]
    assert "Volo il 3 maggio" in corpi[2]["messages"][-1]["content"]
    assert locale_ai.chiedi("Grazie", passi.append, posta)["testo"] == "Prego."
    assert [m["content"] for m in corpi[3]["messages"][1:]] == ["Quando parto?", "Il 3 maggio.", "Grazie"]
    locale_ai.dimentica()


def test_motore_locale_spento_lo_dice(casa, monkeypatch):
    monkeypatch.setattr(locale_ai, "modello", lambda: "x")
    monkeypatch.setattr(locale_ai, "acceso", lambda: False)

    def giu(*a):
        raise ConnectionRefusedError
    assert locale_ai.chiedi("ciao", lambda d: None, giu) == {"ok": False, "errore": "Motore locale spento"}
