"""la chiamata dentro l'app: domanda, registrazione, trascritto. Nei log solo nome dell'app e durata."""
import logging
import threading
import time

from pinflow import chiamata_audio, chiamata_nota, chiamata_vivo, impostazioni

__all__ = ["ChiamateMixin", "esclusa"]

log = logging.getLogger("pinflow")


def esclusa(nome: str, imp: dict) -> bool:
    """L'utente ha scelto «mai» per questa app."""
    return nome.lower() in (x.lower() for x in imp.get("chiamate_mai") or ())


class ChiamateMixin:
    app_chiamata = None  # l'app su cui la barra sta chiedendo o registrando
    registrazione = None
    ultima_nota = None
    _vivo = None
    _t_chiamata = 0.0

    def voce_barra(self) -> tuple[float, float]:
        """Livello e secondi per la barra: quelli della chiamata mentre si registra e non si sta dettando."""
        r = self.registrazione
        if r is not None and self._sessione is None:
            return r.rms, time.monotonic() - r.t0
        return self.rms, self.secondi

    def chiamata_iniziata(self, app) -> None:
        log.info("chiamata riconosciuta: %s", app.nome)
        imp = self.impostazioni
        if not imp.get("chiamate") or not imp.get("acceso", True) or self.registrazione is not None or esclusa(app.nome, imp):
            return
        self.app_chiamata = app  # resta finché dura la chiamata o finché premi la X: il microfono si apre già mentre squilla
        if self._sessione is None:  # non copre mai una dettatura: comparirà appena finisce
            self._suona("inizio")
            self._imposta_stato("chiamata", "Registro?")
            log.info("chiamata: domanda mostrata")

    def riapplica_chiamate(self) -> None:
        """Spenta o esclusa dal pannello mentre la barra chiede: la domanda sparisce. Una registrazione già partita continua."""
        app, imp = self.app_chiamata, self.impostazioni
        if self.registrazione is None and app is not None and (not imp.get("chiamate") or esclusa(app.nome, imp)):
            self.chiamata_no()

    def chiamata_finita(self, app, secondi: float) -> None:
        log.info("chiamata finita: %s, %.0f s", app.nome, secondi)
        if self.registrazione is not None:
            self.chiamata_stop()
        else:
            self.chiamata_no()

    def chiamata_no(self) -> None:
        self.app_chiamata = None
        if self.stato == "chiamata":
            self._imposta_stato("off")

    def chiamata_si(self) -> None:
        app = self.app_chiamata
        if app is None or self.registrazione is not None:
            return
        mic = self.impostazioni.get("microfono", -1)
        log.info("chiamata: registrazione scelta")
        imp = dict(self.impostazioni)
        vivo = chiamata_vivo.TrascrittoVivo(str(imp.get("lingua") or "it"), impostazioni.parole_calde(imp), libero=self._libero_per_trascrivere)
        r = self._fn_registrazione(nome_app=app.nome, microfono=mic if isinstance(mic, int) else -1, su_pcm=vivo.aggiungi, percorso_app=app.percorso)
        try:
            r.avvia()
        except Exception:
            log.warning("chiamata: registrazione non partita", exc_info=True)
            self.app_chiamata = None
            self._suona("errore")
            self._imposta_stato("fallita", "Non riuscita")
            return
        vivo.avvia()
        self.registrazione, self._vivo, self._t_chiamata = r, vivo, time.time()
        log.info("chiamata: registrazione avviata")
        self._imposta_stato("registro")

    def _libero_per_trascrivere(self) -> bool:
        return self._sessione is None and not chiamata_vivo.gpu_occupata()

    def chiamata_annulla(self) -> None:
        """La X mentre si registra: non resta niente su disco."""
        r, self.registrazione, self.app_chiamata = self.registrazione, None, None
        vivo, self._vivo = self._vivo, None
        if vivo is not None:
            vivo.annulla()
        if r is not None:
            threading.Thread(target=r.annulla, name="pinflow-annulla", daemon=True).start()
            log.info("chiamata: registrazione annullata")
        self._imposta_stato("off")

    def chiamata_stop(self) -> None:
        r, app, quando = self.registrazione, self.app_chiamata, self._t_chiamata
        if r is None or app is None:
            return
        vivo, self._vivo = self._vivo, None
        self.registrazione, self.app_chiamata = None, None
        self._stato_lavoro("trascrivo", "Trascrivo")
        threading.Thread(target=self._chiudi_chiamata, args=(r, app.nome, quando, vivo), name="pinflow-trascritto", daemon=True).start()

    def _chiudi_chiamata(self, r, nome: str, quando: float, vivo=None) -> None:
        esito = r.ferma()
        if vivo is not None:
            esito["segmenti"] = vivo.chiudi(float(esito.get("secondi") or 0.0))
            if esito["segmenti"].get("usa_pc") and esito.get("pc"):
                esito["altri"], esito["pc"] = esito["pc"], esito["altri"]
        imp = dict(self.impostazioni)
        nota = self._fn_trascritto(esito, nome, quando, str(imp.get("lingua") or "it"), impostazioni.parole_calde(imp))
        if nota is None:
            self._suona("errore")
            self._stato_lavoro("fallita", "Non riuscita")
        elif nota == "":
            self._stato_lavoro("vuoto", "Nessuna parola")
        else:
            self.ultima_nota = nota
            self._stato_lavoro("salvato", "Salvato")

    def chiamata_apri(self) -> None:
        if self.ultima_nota:
            self._fn_apri_nota(self.ultima_nota)
        self._imposta_stato("off")

    def riprendi_trascritti(self) -> None:
        try:
            chiamata_nota.riprendi_rimasti(chiamata_audio.CARTELLA)
        except Exception:
            log.warning("chiamate: ripresa dei trascritti non riuscita", exc_info=True)
