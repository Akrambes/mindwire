![Mindwire: private voice AI that types what you meant](docs/hero.svg)

# Voice AI, minus the subscription

Today even the simplest tools come with a monthly bill. Want to talk instead of type? Pay every month, and send your voice to someone else's server.

I didn't want either, so I built **Mindwire**: a straight wire from your head to the screen. It puts two AI models on your own computer: one turns speech into text, the other understands when you change your mind. Press a key, talk the way you really talk, and clean text appears at your cursor.

**Zero cloud. Zero subscription. Zero cost.**

[![Tests](https://github.com/Akrambes/mindwire/actions/workflows/test.yml/badge.svg)](https://github.com/Akrambes/mindwire/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-c6ff3d.svg)](LICENSE)
![Windows 10 and 11](https://img.shields.io/badge/Windows-10%20%7C%2011-c6ff3d.svg)

**[Get it running](#get-it-running)** · [How it thinks](#how-it-thinks) · [Rewrite with AI](#rewrite-with-ai) · [Make it yours](#make-it-yours)

![The Mindwire window: the last dictation with the removed words struck through, a week of numbers, and every cleaning step explained](docs/window-home.png)

## What it can do

- **Understands self-corrections.** Say "Monday, no, Wednesday" and only Wednesday is typed.
- **Removes the noise.** "Um", "uh" and words said twice disappear before you see them.
- **Works in every app.** Email, chat, documents, your browser, your AI tools.
- **Rewrites on command.** Select any text and tell the local LLM what to do with it.
- **Knows your vocabulary.** Teach it names and technical terms once.
- **Runs on your graphics card.** 100 seconds of speech becomes text in about 4 seconds on a laptop GPU.
- **Shows its work.** Every word it removed is struck through in your history, so you can check it.
- **Works offline.** Once installed, it needs no internet, no account and no API key.

## How it thinks

One sentence, five steps, about half a second:

![Five steps on your computer: listen, transcribe with Whisper, clean with rules, reason with a local LLM, verify. Then the text appears at your cursor.](docs/pipeline.svg)

**The LLM suggests. The code decides.** Small language models like to "improve" your text, and on my own dictations one quietly dropped real words. So Mindwire never trusts the model blindly:

- It calls the LLM only when it hears you correct yourself.
- It shows the LLM only the words around the correction.
- It compares the answer with what you said, word by word, and accepts only the removal of the wrong part. The LLM cannot add or change a single word.

You can watch this happen. Type a messy sentence into **Try the cleaning** on the home page and see what each step did, what the LLM suggested, and what was accepted.

If the LLM is still waking up, your text arrives right away without it. The full logic is in [how the text is cleaned](docs/text-cleanup.md).

## Get it running

For Windows 10 or 11.

1. Install [uv](https://docs.astral.sh/uv/), a free tool that sets up Python for you. In a terminal:

   ```
   winget install astral-sh.uv
   ```

2. Download this project: **Code > Download ZIP** on this page, then unzip it.
3. Install [Ollama](https://ollama.com), the free engine that runs the LLM. You can skip this and add it later; dictation works without it, but self-corrections and AI rewriting do not.
4. Double-click **`install.cmd`**. It finds your graphics card and downloads the right models.
5. Double-click **`start.cmd`**, press `Ctrl+CapsLock`, and talk.

| | With an NVIDIA card | Without one |
|---|---|---|
| Speech model | Whisper `large-v3-turbo` | Whisper `small.en`, English only |
| LLM | Llama 3.2 3B | Llama 3.2 3B, slower |
| Download | about 3 GB, plus 2 GB for the LLM | about 0.6 GB, plus 2 GB for the LLM |
| Graphics memory | about 4 GB with both models loaded | none |
| Wait after a short sentence | about half a second | 3 to 5 seconds |

**Start it with Windows:** turn on the switch at the bottom of **Settings**.

## Controls

Click the tray icon to open the window. The shortcuts below are the starting ones; click any of them in **Settings** and press new keys to change it.

| To do this | Press |
|---|---|
| Start talking, then stop and type the text | `Ctrl+CapsLock` |
| Stop, type the text and press Enter | `Alt` |
| Cancel | `Esc` |
| Rewrite the selected text by voice | hold `Ctrl+Shift+Win` and speak |
| Run a [voice command](docs/voice-commands.md) | hold `Alt+Win` and speak |
| Pause all shortcuts | `Ctrl+Alt+Win` |

You can say punctuation too: "comma", "question mark", "new line", "new paragraph".

In code editors and terminals the text is only copied, and you paste it yourself, so a half-finished message is never sent. You decide this for each app on the **Apps** page.

## Rewrite with AI

The local LLM also edits text you already have. Select it anywhere, then:

- **Tell it what you want.** Hold `Ctrl+Shift+Win` and say "make this shorter" or "make it friendlier".
- **Press `Win+Alt+1` to polish it.** Fixes grammar and tightens sentences.
- **Press `Win+Alt+2` to turn it into an AI prompt.** Ramble about what you need and get a structured prompt for ChatGPT or Claude.

A real result from `Win+Alt+1`, in 0.6 seconds:

> **Before:** so basically the thing is we was late with the report because the numbers they came in late from the finance team and we had to redo it
>
> **After:** We were late with the report because the numbers from the finance team took longer to arrive than expected, forcing us to redo the entire thing.

Unlike dictation, rewriting gives the LLM a free hand, so read the result before you send it. Add your own on the **Rewrites** page: write an instruction, try it on a sample, give it a shortcut.

## Make it yours

A small display shows what is happening while you talk: listening, thinking, how many words were typed and cut, or that the text is copied and ready to paste.

![The status display in its three styles and in different colours](docs/status-display.png)

Everything is in one window, and changes count right away:

- **Look:** five colours, three styles, three sizes, six places on the screen, dark or light.
- **Words:** names it should listen for, and replacements for what still comes out wrong. "My address" can become your whole address.
- **Apps:** for each program, type the text, type and press Enter, only copy, or keep it private with no history.
- **Rewrites:** your own instructions with your own shortcuts.
- **Cleaning:** switch each step on or off.
- **Models:** pick another speech model and download it with one click, or any LLM you have in Ollama.

![The look settings in the light theme](docs/window-look.png)

Prefer files? Everything is also in `%APPDATA%\whisperkey`, and every option is explained in [`config.defaults.yaml`](src/whisper_key/config.defaults.yaml).

**For developers:** `.\start.cmd --serve` turns Mindwire into a local speech-to-text API that works with tools made for the OpenAI one.

## Privacy

The installer downloads the program and the models. After that, Mindwire starts in offline mode and nothing you say leaves your computer. Your last 2,000 dictations are kept in a local file so you can search them. You can delete one, delete all, or turn the history off.

The window is a page that Mindwire shows only to your own computer. It opens with a secret key that changes at every start, so websites and other programs cannot read it.

## Good to know

- I use it every day on Windows 11 with an NVIDIA card. The Mac code is still here, but I have not tested it, and the installer is for Windows only.
- Self-correction needs a clear cue such as "sorry", "no" or "I mean". When Mindwire is unsure, your words stay as you said them.
- Something not working? Run `.\start.cmd --doctor`, then see [troubleshooting](docs/troubleshooting.md).

## Built on open source

Mindwire started from [Whisper Local](https://github.com/drajb/whisper-local), an open-source dictation app under the MIT license, and a large part of the engine still comes from there. Its authors are named in the [license](LICENSE).

It runs on [OpenAI Whisper](https://github.com/openai/whisper) with [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Ollama](https://ollama.com) with [Llama 3.2](https://ollama.com/library/llama3.2), and [TEN VAD](https://github.com/TEN-framework/ten-vad). See the [changelog](CHANGELOG.md) for what is new.

[MIT license](LICENSE): free to use, change and share.
