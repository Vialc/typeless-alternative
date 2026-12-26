# Typeless Alternative

Speak, and clean, formatted or translated text is pasted into whatever program you are using. Or ask, and read the answer. Everything runs on your computer: Whisper transcribes your voice, and a local model of your choice handles the text.

It is an open alternative to subscription dictation apps such as Typeless. Independent project, not affiliated with Typeless or the company behind it.

**The interface and the prompts are in Brazilian Portuguese**, and only Portuguese was tested as the spoken language. Translation into other languages works from the menu. Help with localization is welcome: the prompts are in `texto.py` and the menu is in `app.py`.

| Action | Key |
|---|---|
| Dictate | tap Right Alt, speak, tap again (or hold while speaking) |
| Translate | hold Right Alt and press Shift |
| Ask, write, or edit the selected text | hold Right Alt and press Space |
| Cancel, or close the answer | Esc |

## Install

You need Windows 11, Python 3.12 or newer, and a local server with an OpenAI-compatible API (llama.cpp, Ollama, LM Studio). An NVIDIA GPU is recommended.

```powershell
powershell -ExecutionPolicy Bypass -File .\instalar.ps1
```

Add `-IniciarComWindows` to start it with Windows. Then open "Typeless Alternative" from the Start menu, click the microphone icon near the clock, choose **Abrir config.json**, and set `servidor_llm` (Ollama: `http://127.0.0.1:11434/v1`, LM Studio: `http://127.0.0.1:1234/v1`) and `modelo_llm`. Quit from the icon and open it again.

It was tested for real only with `llama-server` and a 35B Qwen on an RTX 3080 Ti Laptop. The other servers were only simulated in the automated tests.

## Privacy

Audio stays in memory and is discarded after transcription. Text goes only to the address in `servidor_llm`. The log keeps times and errors, never what you said. The global shortcut requires receiving keyboard events from Windows; other keys are not recorded.

See the [Portuguese README](README.md) for settings, known limits and development notes.

[MIT License](LICENSE)
