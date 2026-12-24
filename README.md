# Dettatura Libera

**Hold a key, speak, release: the text appears where you were typing.** 100% on your PC, no account, no subscription.
[Leggi in italiano](README.it.md)

- **Private.** Audio goes to a Whisper model running on your own machine and is never saved. The app goes online only when *you* press Search or Download.
- **It tells you which model to get.** It looks at your graphics card, memory and processor and recommends one, in plain words. After a 5-second test it uses the *real* speed of your PC instead of an estimate.
- **Search more models.** Look up ready-made models on Hugging Face and see right away whether your PC can run them. Only plain model files are downloaded, never code.
- **Stays out of the way.** Works in any app, gives your graphics card back after a few idle minutes, and remembers the names Whisper gets wrong.

## Install (Windows 10/11, Python 3.10+)

```powershell
pip install "dettatura-libera[nvidia] @ git+https://github.com/<user>/dettatura-libera"
dettatura
```

No NVIDIA card? Drop `[nvidia]`. The first time, a page opens in your browser: press **Download** on the recommended model. Then hold **Ctrl + Alt** and speak.

```powershell
dettatura consiglia              # which model suits this PC
dettatura cerca turbo            # search models from the terminal
```

## Good to know

- Speeds shown as "estimated" come from published faster-whisper benchmarks and can be off by 2x. Press **Try it** to measure yours.
- AMD and Intel graphics cards are not used: the engine (CTranslate2) speeds up on NVIDIA only. On those PCs it runs on the processor.
- Windows does not let a normal program type into windows opened as administrator: there the text waits in the clipboard, press Ctrl+V.
- Dictated text stays in the clipboard, so you can paste it again. It is marked not to sync to the cloud clipboard.

## Development

`pip install -e .[dev]`, then `pytest` and `ruff check .`. Tests never touch the network, the microphone or a real model.
