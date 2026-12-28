# PinFlow

![PinFlow](docs/logo.png)

**Tieni premuto un tasto, parla, lascia: il testo compare dove stavi scrivendo.** Whisper gira sul tuo PC, senza account né abbonamenti. E funziona nei due sensi con i tuoi agenti: parli a Claude Code, a Pi o a un modello locale, e loro possono fare una domanda a *te* e ascoltare la risposta.
[Read in English](README.md)

![PinFlow consiglia un modello Whisper per questo PC](docs/pinflow.png)

- **Detti ovunque.** Tieni `Ctrl + Alt`, parla, lascia. Una barra piccola mostra la voce e le parole mentre arrivano. Dizionario, frasi pronte, uno stile per ogni programma, cronologia.
- **Ti dice quale modello prendere.** Guarda scheda video, memoria e processore e ti consiglia un Whisper in parole semplici. Una prova di 5 secondi mette poi la velocità *vera* del tuo PC al posto della stima. Puoi anche cercare su Hugging Face e vedere subito se il PC regge un modello.
- **Chiedi a un agente.** Accendi **Domande all'agente** in **Impostazioni > Agente**, poi premi `P` mentre detti e la domanda va al motore locale, a Pi o a Claude Code: scegli con `Shift + frecce`. La risposta compare nella barra e può essere letta ad alta voce.
- **Gli agenti chiedono a te.** Con MCP un agente mostra una domanda nella barra e aspetta: rispondi parlando. Può anche farti trascrivere un file audio sul PC.
- **Falla tua.** Vetro liquido con intensità regolabile, sei temi chiari e scuri, e la grandezza della barra e del pannello di risposta: automatica per il tuo schermo, o grande quanto vuoi. La **Modalità leggera** è per i PC meno potenti. Finché il vetro sfoca lo sfondo, la barra non compare in schermate e registrazioni dello schermo.
- **Le tue note, se vuoi.** Indica un vault di Obsidian o una cartella di note Markdown: il motore locale ci cerca dentro per risponderti.

L'app parla italiano e inglese: segue Windows, oppure scegli in **Impostazioni > App**. La dettatura funziona anche in spagnolo, francese, tedesco e portoghese.

## Installazione (Windows 10/11, Python 3.11 o più recente)

```powershell
pip install "pinflow[nvidia] @ git+https://github.com/collabwithglab-rgb/pinflow"
pinflow
```

A questo comando serve [Git](https://git-scm.com/). Senza scheda NVIDIA togli `[nvidia]`. Non installare `pinflow` da PyPI: quel nome è di un altro progetto. La prima volta si apre la finestra: vai in **Modelli**, premi **Scarica e usa**, poi tieni `Ctrl + Alt` e parla.

| Comando | Che cosa fa |
|---|---|
| `pinflow` | apre l'app |
| `pinflow consiglia` | quale modello va bene per questo PC |
| `pinflow cerca turbo` | cerca modelli dal terminale |
| `pinflow installa` / `disinstalla` | mette o toglie l'icona sul desktop e l'avvio con Windows |
| `pinflow voci` | installa la voce naturale sul PC (Kokoro, circa 3 GB) |
| `pinflow mcp` | il server MCP, lo avviano gli agenti |

Si apre in una finestra sua: `F11` per lo schermo intero, `Ctrl +` e `Ctrl -` per ingrandire o rimpicciolire tutto, `Ctrl 0` per tornare come prima. Usa WebView2, che in Windows 11 c'è già; dove manca, la pagina si apre in una finestra di Edge o Chrome.

## Collega gli agenti

In **Impostazioni > Collegamento MCP** accendi **Gli agenti possono parlarti**, poi premi **Claude Code** o **Pi**. Per Claude Desktop, Cursor e altri, **Copia per altri** copia il blocco da incollare nelle loro impostazioni MCP.

**Motore locale:** va bene qualsiasi server compatibile OpenAI (llama.cpp, LM Studio, Ollama). Il suo indirizzo va in **Impostazioni > Agente**.

## Che cosa esce dal PC

Niente, finché non lo decidi tu. Ogni voce qui sotto è spenta, o aspetta un tuo clic.

| Quando | Che cosa esce |
|---|---|
| Premi Cerca o Scarica | le parole cercate, verso Hugging Face |
| Metti una chiave Groq e accendi quello che la usa | l'audio quando il PC è occupato, o il testo da correggere o riscrivere, verso Groq |
| Chiedi a Claude Code, o a Pi con un modello online | la domanda, verso quel servizio |
| Accendi il vault anche per Pi e Claude Code | le note che leggono, verso quel servizio |

- In **Impostazioni > Cosa può uscire dal PC** ci sono tutte le scelte. **Tutto sul PC** spegne insieme ogni servizio online; altrimenti scegli uno per uno: audio, testi, domande riservate. Cercare e scaricare modelli usa comunque internet, solo quando premi il pulsante.
- **Il microfono si apre solo quando premi il tasto**, mai perché lo chiede un agente. Se accendi la registrazione delle chiamate, te lo chiede ogni volta.
- La porta per gli agenti ascolta solo su `127.0.0.1`, con un segreto nuovo a ogni avvio, e a interruttore spento non esiste.
- Note e cartelle che nel nome parlano di password o segreti non si leggono mai. Una password dentro un'altra nota non viene riconosciuta: tienila altrove.
- Di base Pi e Claude Code leggono e rispondono, ma non cambiano file. Con **Lasciali agire** possono farlo.
- **Registrare le chiamate:** in molti Paesi serve il consenso di tutti. Avvisa prima gli altri. Di base è spento.

## Buono a sapersi

- Le velocità stimate vengono da misure pubblicate di faster-whisper e possono sbagliare anche del doppio: premi **Prova** per misurare la tua.
- Le schede AMD e Intel non vengono usate: il motore (CTranslate2) accelera solo su NVIDIA. Lì lavora il processore.
- Windows non lascia scrivere nelle finestre aperte come amministratore: il testo ti aspetta negli appunti, premi `Ctrl+V`.

## Fallo tuo

Puoi collegare un motore, degli agenti o delle voci tue da una cartella privata, senza copiare il progetto, e altri programmi possono sapere quando stai dettando: vedi [Integrating PinFlow](docs/INTEGRATIONS.md) (in inglese).

Licenza MIT.
