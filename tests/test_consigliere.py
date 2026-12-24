"""Il consigliere su PC finti: la scelta deve restare sensata quando si toccano numeri e formule."""
import pytest

from dettatura import modelli


def pc(vram=0, ram=16000, fili=8, libera=None, disco=200_000):
    return {"scheda": {"nome": "x", "mb": vram, "libera_mb": vram if libera is None else libera} if vram else None,
            "ram_mb": ram, "fili": fili, "disco_mb": disco}


@pytest.mark.parametrize("macchina, lingua, atteso", [
    (pc(12288, 32000, 12), "it", "large-v3-turbo"), (pc(4096), "it", "large-v3-turbo"), (pc(12288), "en", "distil-large-v3.5"),
    (pc(), "it", "small"), (pc(), "en", "small.en"), (pc(ram=8000, fili=4), "it", "base"), (pc(ram=4000, fili=2), "it", "tiny"),
    (pc(disco=600), "it", "tiny"), (pc(disco=100), "it", None)])
def test_scelta(macchina, lingua, atteso):
    assert modelli.consiglia(macchina, lingua)["scelto"] == atteso


def test_i_modelli_solo_inglesi_non_si_propongono_agli_altri():
    assert not any(m["solo_en"] for m in modelli.consiglia(pc(), "it")["modelli"])


def test_una_misura_vera_vince_sulla_stima():
    turbo = next(m for m in modelli.CATALOGO if m["id"] == "large-v3-turbo")
    esito = modelli.consiglia(pc(), "it", {f"{turbo['repo']}|cpu": 1.2})
    assert esito["scelto"] == "large-v3-turbo"
    assert next(m for m in esito["modelli"] if m["id"] == "large-v3-turbo")["misurata"] is True


def test_scheda_occupata_e_modello_sconosciuto():
    turbo = next(m for m in modelli.CATALOGO if m["id"] == "large-v3-turbo")
    assert modelli.valuta(turbo, pc(12288, libera=500))["avvisi"] == ["scheda_occupata"]
    nuovo = {"id": "n", "repo": "a/n", "mb": 1600, "qualita": None, "cpu_s": None, "gpu_s": None, "solo_en": False}
    assert (modelli.valuta(nuovo, pc())["attesa_s"], modelli.valuta(nuovo, pc())["perche"]) == (None, "da_provare")
