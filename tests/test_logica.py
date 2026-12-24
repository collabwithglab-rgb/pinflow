"""test logica pura (impostazioni, pulizia, statistiche) senza Windows."""
from datetime import date, timedelta
from pathlib import Path

import pytest

from pinflow import impostazioni, pulizia, statistiche


def test_impostazioni_predefiniti_file_rotto_e_atomico(tmp_path: Path):
    f = tmp_path / "impostazioni.json"
    imp0 = impostazioni.carica(f)
    assert imp0["acceso"] is True
    assert imp0["tasto"] == [0xA2, 0xA4]
    assert imp0["modo"] == "entrambi"
    assert imp0["tieni_pronto"] == 60
    assert imp0["posizione"] == "basso"

    # File corrotto -> ritorna predefiniti senza eccezione
    f.write_text("{rotto", encoding="utf-8")
    assert impostazioni.carica(f)["modo"] == "entrambi"

    # Salvataggio atomico + rifiuto di AltGr (0xA5)
    salvato = impostazioni.salva(
        {
            "acceso": False,
            "tasto": [0xA2, 0xA5],
            "modo": "tocco",
            "tieni_pronto": "sempre",
            "posizione": "alto",
            "dizionario": [
                {"dico": "la mia mail", "scrivi": "nome@esempio.it"},
                {"dico": "Kubernetes", "scrivi": ""},
            ],
        },
        f,
    )
    assert salvato["acceso"] is False
    assert salvato["tasto"] == [0xA2]  # 0xA5 scartato
    assert salvato["modo"] == "tocco"
    assert salvato["tieni_pronto"] == "sempre"
    assert salvato["posizione"] == "alto"
    assert impostazioni.parole_calde(salvato) == ["Kubernetes"]  # la mail è una sostituzione, non una parola da sentire
    assert not list(tmp_path.glob("*.tmp"))


def test_pulizia_esitazioni_ripetizioni_dizionario_url_e_numeri():
    diz = [
        {"dico": "la mia mail", "scrivi": "nome@esempio.it"},
        {"dico": "mia", "scrivi": "TUA"},
        {"dico": "kubernetes", "scrivi": "Kubernetes"},
        {"dico": "che", "scrivi": "CHE_ERRORE"},
    ]
    # Le voci più lunghe ("la mia mail") vincono su "mia"; "che" non tocca dentro "checche" o "perché"
    assert pulizia.pulisci("no no, ciao ciao e piano piano il il file") == "No no, ciao ciao e piano piano il file"
    t = "ehm, ciao controlla controlla la mia mail su kubernetes , guarda https://ehm.it/che/che e 10 10 barche!"
    diz_senza_che = [d for d in diz if d["dico"] != "che"]
    out = pulizia.pulisci(t, diz_senza_che, attiva=True)
    assert out == "Ciao controlla nome@esempio.it su Kubernetes, guarda https://ehm.it/che/che e 10 10 barche!"

    # Mai toccare dentro una parola ("checche", " amichevole ")
    out2 = pulizia.pulisci("uhm mmm che che checche vanno bene .", [{"dico": "va", "scrivi": "VA"}], attiva=True)
    assert out2 == "Che checche vanno bene."

    # Con attiva=False non toglie esitazioni né doppie ma applica dizionario e spazi
    out3 = pulizia.pulisci("ehm ciao ciao kubernetes", [{"dico": "kubernetes", "scrivi": "Kubernetes"}], attiva=False)
    assert out3 == "ehm ciao ciao Kubernetes"


def test_statistiche_solo_numeri_90_giorni_e_20_latenze(tmp_path: Path):
    f = tmp_path / "statistiche.json"
    oggi = date(2026, 11, 3)
    vecchio = (oggi - timedelta(days=95)).isoformat()
    dentro = (oggi - timedelta(days=89)).isoformat()
    f.write_text(
        '{"giorni": {"'
        + vecchio
        + '": {"parole": 500, "secondi": 120, "risposte": 5}, "'
        + dentro
        + '": {"parole": 100, "secondi": 30, "risposte": 2}}, "latenze_ms": [100]}',
        encoding="utf-8",
    )

    for i in range(25):
        statistiche.registra(parole=40, secondi=20.0, latenza_ms=200 + i * 10, percorso=f, oggi=oggi)

    stato = statistiche.carica(f, oggi=oggi)
    assert vecchio not in stato["giorni"]
    assert dentro in stato["giorni"]
    assert len(stato["latenze_ms"]) == 20
    assert stato["latenze_ms"][0] == 250

    riep = statistiche.riepilogo(f, oggi=oggi)
    assert riep["parole_oggi"] == 1000
    assert riep["risposte_oggi"] == 25
    assert riep["wpm_oggi"] == 120  # 1000 parole in 500s (8.333 min) = 120 WPM
    assert riep["min_risparmiati"] == 17  # 1000/40 = 25 min - 8.33 min = 16.67 -> 17 min
    assert len(riep["settimana"]) == 7 and riep["settimana"][-1]["oggi"] is True

    # Verifica che non accetti stringhe come conteggio parole
    with pytest.raises(TypeError):
        statistiche.registra("testo vietato", 1.0, 100, percorso=f, oggi=oggi)  # type: ignore[arg-type]
