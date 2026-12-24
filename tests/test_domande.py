"""punto interrogativo nelle domande all'agente (regola fissa, niente modelli)."""
import pytest

from pinflow.domande import metti_punti

__all__ = []


@pytest.mark.parametrize("prima,dopo", [
    ("Quando ho il prossimo esame.", "Quando ho il prossimo esame?"),
    ("Cosa ho in agenda domani", "Cosa ho in agenda domani?"),
    ("Mi dici che tempo fa a Catania.", "Mi dici che tempo fa a Catania?"),
    ("Puoi spostare la palestra alle 18.", "Puoi spostare la palestra alle 18?"),
    ("Perché il bot ci ha messo tanto.", "Perché il bot ci ha messo tanto?"),
    ("Domani c'è lezione, vero.", "Domani c'è lezione, vero?"),
    ("C'è qualcosa di nuovo nella posta.", "C'è qualcosa di nuovo nella posta?"),
    ("Ho finito il capitolo 3. Quanti me ne mancano.", "Ho finito il capitolo 3. Quanti me ne mancano?"),
    ("Secondo te conviene studiare stasera", "Secondo te conviene studiare stasera?"),
])
def test_domande(prima, dopo):
    assert metti_punti(prima) == dopo


@pytest.mark.parametrize("testo", [
    "Quando arrivo, chiamami.",
    "Come ti dicevo, domani non posso.",
    "Segna in agenda la palestra alle 18.",
    "Dimmi quando è il prossimo esame.",
    "Ho fatto la spesa.",
    "Chi va piano va sano e lontano!",
    "Quando ho il prossimo esame?",
    "Non lo so...",
    "",
])
def test_affermazioni_e_ordini_restano(testo):
    assert metti_punti(testo) == testo
