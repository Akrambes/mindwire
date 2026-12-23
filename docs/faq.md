# FAQ

## Privacy & data

### Is my audio sent anywhere?
**No.** The speech model runs on your computer. The internet is used only for:

1. **Installing:** `install.cmd` downloads the program parts and the models.
2. **Update check:** off by default. If you turn on `update_check.enabled`, it asks GitHub once a day for a newer version.

The self-correction model (Ollama) also runs on your computer.

### Does it work without internet?
Yes. `start.cmd` starts the app in offline mode. To get another speech model, pick it in **Settings** while you are online.

### Are my transcripts stored anywhere?
Locally only, by default:
- `transcripts.jsonl` — last 2000 entries, shown on the **History** page. You can turn this off in **Settings**
- `stats.jsonl` — metadata only (char count, app name, duration), never the text itself
- `app.log` — only if `logging.log_transcriptions: true` (default: false)

Delete the files in `%APPDATA%\whisperkey\` (Windows) or `~/.whisperkey/` (macOS) any time.

## Technical

### Which speech model should I use?

| Model | Size | Good for |
|---|---|---|
| `base` | 141 MB | Old or slow computers |
| `small.en` | 464 MB | No graphics card, English only |
| `medium.en` | 1.5 GB | Smaller graphics cards, English only |
| `large-v3-turbo` | 1.6 GB | NVIDIA card. Best mix of speed and accuracy, many languages |

Pick one in **Settings**. If it is not on your computer yet, a download button appears.

### What about AMD cards or a Mac?
The code supports both, but I have not tested them. See the [GPU guide](gpu-setup.md).

### How do I teach it names?
On the **Words** page. **Names to listen for** are given to the speech model before every dictation. **Always replace** fixes what still comes out wrong. To add many at once: `.\start.cmd --import-vocab FOLDER` scans a folder of text files and merges the top hotwords automatically.

### Can I use this as a server / API?
Yes! `.\start.cmd --serve` starts a **local OpenAI-compatible HTTP server** on `http://127.0.0.1:7777`. Drop-in for any tool that expects `POST /v1/audio/transcriptions` (Cursor, VS Code Continue, Open WebUI, etc.) — point them at your local server with a dummy API key. Fully offline, runs the same model you use for dictation.

## App behaviour

### Why does the tray icon disappear on Windows?
Windows 10/11 hides tray icons by default. Click the `^` arrow on the right of the taskbar and **drag** the Mindwire icon out into the visible tray area to pin it.

### How do I start it when I log in?
Turn on **Start with Windows** at the bottom of **Settings**.

### Can I use voice punctuation in another language (e.g. Polish)?
Yes. The built-in "comma / period / open paren" triggers are English, but you can
define your own under `postprocess.inline_formatting_replacements` in
`user_settings.yaml`:

```yaml
postprocess:
  inline_formatting: true
  inline_formatting_replacements:
    - phrase: przecinek      # comma
      replacement: ","
    - phrase: strzałka       # arrow
      replacement: "→"
```

By default your list *replaces* the English one; set `inline_formatting_extend: true`
to keep the English defaults and add yours on top. Matching is whole-word and
case-insensitive. This runs after Whisper and before any optional Ollama cleanup,
so it's a reliable, deterministic step regardless of which local LLM you use.

**Spoken cue words get extra punctuation from Whisper.** When you say "comma",
Whisper hears speech and adds its own commas/periods around it based on prosody, so
`hello comma world` often transcribes as `Hello, comma, world.` — and a plain swap
leaves `Hello,, world.` Turn on `inline_formatting_absorb_punctuation: true` and each
cue phrase also eats the commas/periods/whitespace hugging it; put the spacing you
want into the replacement string:

```yaml
postprocess:
  inline_formatting: true
  inline_formatting_absorb_punctuation: true
  inline_formatting_replacements:
    - phrase: przecinek
      replacement: ", "
    - phrase: strzałka
      replacement: " → "
```

`Hello, comma, and welcome, arrow. Common greeting.` then comes out as
`Hello, and welcome → Common greeting.`

### Can I change the shortcuts?
Yes. In **Settings**, click a shortcut and press the new keys. It works right away.

### Does it work with games / fullscreen apps?
Mostly yes — hotkeys are registered globally. Some fullscreen-exclusive games (especially anti-cheat-protected) might suppress all global hotkeys. Switch to windowed fullscreen if you hit this.

### Can I dictate to multiple apps at once?
Mindwire always delivers to the **foreground** app at the moment delivery starts. If you switch windows mid-recording, the text goes wherever you ended up.

## Support

### I found a problem or have an idea
Open an [issue](https://github.com/Akrambes/mindwire/issues). For problems, include the output of `.\start.cmd --doctor`.
