"""Invio ferma la dettatura a mani libere, come il secondo tocco di Ctrl+Alt.

A mani libere = partita con un tocco di Ctrl+Alt (INIZIA_BLOCCA) o con Ctrl+Alt lasciati presto (BLOCCA): la sessione è
«bloccato». Lì Invio ferma, trascrive e scrive il testo come sempre (spunta della barra compresa) e non arriva all'app aperta:
lo ferma il gancio di `tasto_agente` (`mani_libere`), acceso qui anche con agente e riscrivi spenti. Nella tenuta (Ctrl+Alt
giù) nulla cambia: Invio resta dell'app e, ad agente spento, il gancio resta spento. Dopo P o R Invio resta quello di prima
(domanda all'agente, riscrittura). Il «premi invio» detto a voce è un'altra cosa (`comandi_voce`).
"""
import logging

from pinflow.tasto_agente import INVIA

__all__ = ["InvioMixin"]

log = logging.getLogger("pinflow")


class InvioMixin:
    def _mani_libere(self, sessione: dict | None) -> None:
        """All'inizio di ogni dettatura e al BLOCCA: dice al gancio se Invio ferma. Lo accende solo se agente e riscrivi
        sono spenti (altrimenti è già acceso da loro, e una P o una R hanno già il loro modo)."""
        if sessione is None:
            return
        with self._lock_gancio:  # come P e R: scheda, gancio e registrazione sempre d'accordo
            libera = sessione.get("stato") == "bloccato" and not sessione.get("cerca")
            self.gancio.mani_libere = libera
            if libera and self._sessione is sessione and not (self.agente_attivo() or self.riscrivi_attivo()):
                self.gancio.accendi("registra")

    # ---- Agganci (super() = RiscriviMixin, poi AgenteMixin) ----
    def _agente_inizio(self, sessione: dict) -> None:
        with self._lock_gancio:
            self.gancio.mani_libere = False  # mai quello della dettatura di prima, nemmeno per un attimo
            super()._agente_inizio(sessione)
            self._mani_libere(sessione)

    def _evento_gancio(self, evento: str, verso: int) -> None:
        with self._lock_gancio:
            s = self._sessione
            if (evento == INVIA and s is not None and s.get("stato") == "bloccato"
                    and not (s.get("cerca") or s.get("agente") or s.get("riscrivi"))):
                log.info("dettatura: invio da tastiera a mani libere")
                self.ferma_da_barra()  # come il secondo tocco: Ctrl+Alt attende il rilascio, poi torna a riposo
                return
        super()._evento_gancio(evento, verso)
