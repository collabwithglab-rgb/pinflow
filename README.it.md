# Dettatura Libera

**Tieni premuto un tasto, parla, lascia: il testo compare dove stavi scrivendo.** Tutto sul tuo PC, senza account né abbonamenti.
[Read in English](README.md)

- **Privata.** L'audio va a un modello Whisper sul tuo computer e non viene mai salvato. Il programma esce su internet solo quando premi *tu* Cerca o Scarica.
- **Ti dice quale modello prendere.** Guarda scheda video, memoria e processore e te ne consiglia uno, in parole semplici. Dopo una prova di 5 secondi usa la velocità *vera* del tuo PC al posto della stima.
- **Cerca altri modelli.** Trova su Hugging Face quelli già pronti e ti dice subito se il tuo PC li regge. Scarica solo i file del modello, mai programmi.
- **Non dà fastidio.** Funziona in ogni programma, restituisce la scheda video dopo qualche minuto di riposo e ricorda i nomi che Whisper sbaglia.

## Installazione (Windows 10/11, Python 3.10 o più recente)

```powershell
pip install "dettatura-libera[nvidia] @ git+https://github.com/<utente>/dettatura-libera"
dettatura
```

Senza scheda NVIDIA togli `[nvidia]`. La prima volta si apre una pagina nel browser: premi **Scarica** sul modello consigliato, poi tieni premuto **Ctrl + Alt** e parla.

## Buono a sapersi

- Le velocità «stimate» vengono dai tempi pubblicati da faster-whisper e possono sbagliare anche del doppio: premi **Provalo** per misurare la tua.
- Le schede AMD e Intel non si usano: il motore accelera solo su NVIDIA. Su quei PC lavora il processore.
- Nelle finestre aperte come amministratore Windows non lascia scrivere: il testo resta negli appunti, premi Ctrl+V.
