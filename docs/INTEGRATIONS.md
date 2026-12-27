# Integrating PinFlow

Three ways in, from the simplest. The first shares numbers only. The second hands an agent the answers you choose to speak and the files you ask it to transcribe. The third runs your own code.

## 1. Know when someone is dictating

`%LOCALAPPDATA%\PinFlow\segnale.json` lets another program (a local LLM engine, for example) step back from the GPU while Whisper works.

| Field | Meaning |
|---|---|
| `v` | contract version, `1`. Ignore the file if you don't know the version |
| `pid` | PinFlow's process. If it is not alive, ignore the file |
| `detta_adesso` | `true` while recording |
| `dettatura_da` | Unix time of the last start or end of a dictation, `null` if none since launch |

It never contains text, words, app names or keys. Read only. A sensible rule: the GPU belongs to PinFlow while `detta_adesso` is true and for about two minutes after `dettatura_da`. To know how much memory Whisper uses, measure the process.

`statistiche.json`, in the same folder, holds daily counts (words, dictations, seconds) and no text.

## 2. Talk through PinFlow

`pinflow mcp` is an MCP server: ask the person a question and get the spoken answer, transcribe a file, read a reply aloud. It is off until the person turns it on, and stays off while **Everything on this PC** is on.

## 3. Your own private add-on

Do you want your own transcription engine, your own agents or your own voices, without forking? Keep them in a folder **outside this repository**:

1. Create a folder with an `__init__.py` that defines `aggiunta()` and returns an `Aggiunta` (see [`pinflow/estensione.py`](../pinflow/estensione.py): every hook is optional).
2. Write the full path of that folder in `%LOCALAPPDATA%\PinFlow\estensione.txt`.

```python
from pinflow.estensione import Aggiunta

from . import my_engine  # trascrivi, scalda, stato, prepara, pezzo

def aggiunta():
    return Aggiunta(versione=1, motore=my_engine)
```

- PinFlow stays identical to this repository, so `git pull` keeps working and nothing of yours ends up in a commit.
- If you replace the agents you must say, for each one, whether it is `riservato` (private): the text of those questions is never sent to the online correction. Whether their audio may use Groq and which voice reads the answers are the person's choice in **Settings > What can leave this PC** and **Settings > Agent**.
- A voice engine counts as online unless its class says `sul_pc = True`. With **Everything on this PC** on, online voices and agents that are not `riservato` do not run.
- If the file is there and the add-on fails, PinFlow does not start. Falling back to the built-in agents could send a private question to the wrong place.
- The same happens if `estensione.txt` disappears after an add-on was in use. To stop using it on purpose, write `nessuna` (none) in the file.
- The add-on runs with your permissions. Only point it at code you trust.
