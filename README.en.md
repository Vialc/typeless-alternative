# Typeless Alternative

Speak, and clean, formatted or translated text is pasted into whatever program you are using. Or ask, and read the answer. Whisper transcribes your voice on your computer, if it is capable enough, or a provider does it. The text is handled by the provider you choose, including through your own ChatGPT subscription.

It is an open alternative to subscription dictation apps such as Typeless. Independent project, not affiliated with Typeless or the company behind it.

**The interface and the prompts are in Brazilian Portuguese**, and only Portuguese was tested as the spoken language. Translation into other languages works from the menu. Help with localization is welcome: the prompts are in `texto.py` and the menu is in `app.py`.

| Action | Key |
|---|---|
| Dictate | tap Right Alt, speak, tap again (or hold while speaking) |
| Translate | hold Right Alt and press Shift |
| Ask, write, or edit the selected text | hold Right Alt and press Space |
| Cancel, or close the answer | Esc |

## Install

You need Windows 11 and Python 3.12 or newer.

```powershell
powershell -ExecutionPolicy Bypass -File .\instalar.ps1
```

Add `-IniciarComWindows` to start it with Windows. The installer checks whether your computer can run Whisper by timing a real sentence, then opens a window with two independent choices. You can change them later under **Provedores...** in the microphone icon near the clock.

| | Options |
|---|---|
| Transcription | local Whisper (if it passed the check), Groq, OpenRouter, Gemini, Grok (xAI), OpenAI |
| Text | ChatGPT subscription (Plus or Pro), or OpenRouter (browser sign-in or key), or an API key for Gemini, OpenAI, Claude or Grok, or a local OpenAI-compatible server |

Only ChatGPT offers an [official sign-in](https://developers.openai.com/siwc/token-sharing-open-source/) that lets open-source programs use your own subscription. Anthropic [does not allow it](https://code.claude.com/docs/en/legal-and-compliance), and xAI limits it to [partners](https://docs.grok.com/build/agents-window/security/oauth-applications.md), so Claude and Grok need an API key, billed separately. The Antigravity [terms](https://antigravity.google/terms) also forbid it; use a Gemini API key instead, which Google AI Pro and Ultra [monthly credits](https://aistudio.google.com/docs/google-ai-plans) can pay for. On the Gemini free tier, Google may use and review what you send. The model list in the providers window shows what your account, or your local server, offers.

Tested for real: Windows 11, local Whisper on GPU and CPU, and `llama-server` with a 35B Qwen. The ChatGPT sign-in was tested with a real account. For the other online providers, only the addresses and the rejection of an invalid key were checked; the rest, including the OpenRouter sign-in, was tested against simulated servers.

## Privacy

With local Whisper, audio never leaves your computer. Otherwise it is sent to the transcription provider you chose, and text goes to the text provider you chose. Audio is kept in memory only. Keys are encrypted by Windows for your user account. The log keeps times and errors, never what you said. The global shortcut requires receiving keyboard events from Windows; other keys are not recorded.

See the [Portuguese README](README.md) for settings, known limits and development notes.

[MIT License](LICENSE)
