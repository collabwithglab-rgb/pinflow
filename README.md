# PinFlow

![PinFlow](docs/logo.png)

**Hold a key, speak, release: the text appears where you were typing.** Whisper runs on your PC, with no account and no subscription. And it works both ways with your coding agents: talk to Claude Code, Pi or a local model, and let them ask *you* a question and hear the answer.
[Leggi in italiano](README.it.md)

![PinFlow recommends a Whisper model for this PC](docs/pinflow.png)

- **Dictate anywhere.** Hold `Ctrl + Alt`, speak, release. A small bar shows your voice and the words as they come. Dictionary, voice snippets, a style per app, history.
- **It tells you which model to get.** It looks at your graphics card, memory and processor and recommends a Whisper model in plain words. A 5-second test then replaces the estimate with the *real* speed of your PC. You can also search Hugging Face and see right away whether your PC can run a model.
- **Ask an agent.** Turn on **Questions to the agent** in **Settings > Agent**, then press `P` while dictating and the question goes to your local model, Pi or Claude Code: pick with `Shift + arrows`. The answer appears in the bar, and can be read aloud.
- **Agents can ask you.** Through MCP, an agent shows a question in the bar and waits. You answer by talking. It can also have audio files transcribed on your PC.
- **Make it yours.** Liquid glass with adjustable intensity, six themes in light and dark, and the size of the bar and of the answer panel: automatic for your screen, or as big as you like. **Lightweight mode** suits slower PCs. While the glass blurs the background, the bar does not show up in screenshots and screen recordings.
- **Your notes, if you want.** Point it at an Obsidian vault or any folder of Markdown notes: the local model searches it to answer you.

The app speaks English and Italian: it follows Windows, or you choose in **Settings > App**. Dictation also works in Spanish, French, German and Portuguese.

## Install (Windows 10/11, Python 3.11+)

```powershell
pip install "pinflow[nvidia] @ git+https://github.com/collabwithglab-rgb/pinflow"
pinflow
```

This command needs [Git](https://git-scm.com). No NVIDIA card? Drop `[nvidia]`. Do not install `pinflow` from PyPI: that name belongs to another project. The first time, the window opens: go to **Models**, press **Download and use**, then hold `Ctrl + Alt` and speak.

| Command | What it does |
|---|---|
| `pinflow` | opens the app |
| `pinflow consiglia` | which model suits this PC |
| `pinflow cerca turbo` | search models from the terminal |
| `pinflow installa` / `disinstalla` | add or remove the desktop shortcut and the start with Windows |
| `pinflow voci` | install the natural local voice (Kokoro, about 3 GB) |
| `pinflow mcp` | the MCP server, started by the agents |

It opens in its own window: `F11` for full screen, `Ctrl +` and `Ctrl -` to make everything bigger or smaller, `Ctrl 0` to go back. It uses WebView2, already part of Windows 11; where it is missing, the page opens in an Edge or Chrome window.

## Connect your agents

In **Settings > MCP connection** turn on **Agents can talk to you**, then press **Claude Code** or **Pi**. By hand:

```powershell
claude mcp add --scope user pinflow -- python -m pinflow mcp
```

For Claude Desktop, Cursor and others, **Copy for others** copies the block to paste in their MCP settings.

| Tool | What it does |
|---|---|
| `ask_by_voice` | shows you a question and returns your spoken answer |
| `speak` | reads a short text aloud |
| `transcribe_file` | transcribes an audio or video file (needs `ffmpeg`) |
| `vault_search`, `vault_read` | search and read your notes, only if you allow it |

**Local model:** any OpenAI-compatible server works (llama.cpp, LM Studio, Ollama). Put its address in **Settings > Agent**.

## What leaves your PC

Nothing, until you decide otherwise. Every item below is off, or waits for your click.

| When | What goes out |
|---|---|
| You press Search or Download | the words you search, to Hugging Face |
| You add a Groq key and turn on what uses it | audio when the PC is busy, or the text to fix or rewrite, to Groq |
| You ask Claude Code, or Pi with an online model | your question, to that service |
| You turn on the vault for Pi and Claude Code | the notes they read, to that service |

- **Settings > What can leave this PC** holds every choice. **Everything on this PC** switches all online services off at once; otherwise you pick them one by one: audio, text, private questions. Searching and downloading models still needs the internet, only when you press the button.
- **The microphone only opens when you press the key**, never because an agent asked. If you turn on call recording, it always asks you first.
- The local door for agents listens on `127.0.0.1` only, with a new secret at every start, and does not exist while the switch is off.
- Notes and folders whose name mentions passwords or secrets are never read. Passwords inside other notes are not recognised: keep them elsewhere.
- By default Pi and Claude Code can read and answer but not change files. **Let them act** lifts that.
- **Recording calls:** many countries require everyone's consent. Tell the others first. It is off by default.

## Good to know

- Estimated speeds come from published faster-whisper benchmarks and can be off by 2x. Press **Test** to measure yours.
- AMD and Intel graphics cards are not used: the engine (CTranslate2) speeds up on NVIDIA only. There it runs on the processor.
- Windows does not let a normal program type into windows opened as administrator: the text waits in the clipboard, press `Ctrl+V`.

## Make it yours

You can plug in your own engine, agents or voices from a private folder, without forking, and other programs can know when you are dictating: see [Integrating PinFlow](docs/INTEGRATIONS.md).

## Development

`pip install -e .[dev]`, then `pytest` and `ruff check .`. Tests never touch the network, the microphone or a real model, and one of them fails if a file holds a key, a home network address or a personal path: run it before you commit, because on GitHub it only runs after the push.

MIT license.
