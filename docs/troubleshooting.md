# Troubleshooting

Most issues are caught by `.\start.cmd --doctor` or `.\start.cmd --selftest`. Run one of those first.

If you need to file a bug, run:

```bash
start.cmd --bundle-logs
```

This creates a zip with redacted logs, `--doctor` output, and recent crashes. Attach it to your issue.

## Quick reference

| Symptom | Most likely cause | Fix |
|---|---|---|
| "Windows protected your PC" when running `install.cmd` | Windows warns about scripts from the internet | Click **More info > Run anyway**. You can open the file in Notepad first to read it |
| Nothing happens after `start.cmd` | The speech model is loading, or start failed | Wait a minute. Then run `.\start.cmd --console` to see the messages |
| A new speech model does not load | It is not downloaded | Pick it in **Settings** and press **Download** |
| The window does not open | Edge and Chrome are both missing | It opens in your normal browser instead. `.\start.cmd --console` shows the messages |
| `DLL load failed ... Application Control policy` | Smart App Control blocked a file | Run `install.cmd` again; it uses versions that are normally allowed |
| Recording starts but no text appears | Default Whisper task changed accidentally | **Settings > Language you speak**, and tray icon > **Mode > Dictation** |
| First word is cut off | (Should be fixed by pre-roll) Mic was slow to wake | Check `audio.host` is set to `WASAPI` on Windows |
| Hotkey does nothing | Another app holds the same combination | **Settings > Shortcuts**: click it and press other keys |
| Text appears as ALL CAPS | Caps Lock was on when hotkey pressed | Push-to-talk releases reset modifiers — try toggling Caps Lock off |
| "Mic captured pure silence" in `--selftest` | OS denied mic permission to your shell/terminal | Windows: Settings → Privacy & Security → Microphone. macOS: System Settings → Privacy & Security → Microphone |
| Tray icon missing | Windows hides tray icons by default | Click the `^` in the taskbar, drag the Mindwire icon out |
| "Could not register hotkeys" | Another instance is already running, or another app owns the combo | `.\start.cmd --quit` then relaunch. Or change the hotkey |
| GPU not used despite `device: cuda` | CTranslate2 CUDA runtime not installed | Run `install.cmd` again |
| Transcription accuracy is poor | Tiny model + noisy environment | Pick a bigger model in **Settings**. For noise, run `scripts\python.cmd -m pip install noisereduce` and set `audio.noise_suppression.enabled: true` in the settings file |
| Self-corrections do nothing | Ollama is not installed or not running, or no clear cue was heard | Install [Ollama](https://ollama.com), run `install.cmd` again, and see [how it works](text-cleanup.md#self-corrections) |
| Audio device unplugged mid-recording | USB mic disconnect | App should auto-recover to default input. If not, restart the app |
| Settings change didn't take effect | A few settings need a restart | Press **Restart now** at the top of **Settings** |
| `pyperclip.PyperclipException` on macOS | Missing `pbcopy`/`pbpaste` permissions | Open System Settings → Privacy → Accessibility, add Terminal |
| Stale lock prevents launch | Previous instance crashed without cleanup | `.\start.cmd --quit` clears the lock. As a last resort delete `%APPDATA%\whisperkey\WhisperKeyLocal.pid` |

## When all else fails

1. **Reset the settings:** **Settings > Reset settings**. Your names, replacements, rewrites and history stay.
2. **Reinstall:** delete the `runtime` folder and run `install.cmd` again.
3. **Wipe everything:** delete the entire `%APPDATA%\whisperkey` directory — this resets settings, dictionary, stats, transcript history.
4. **Ask for help:** run `.\start.cmd --bundle-logs` and describe the problem in a [new issue](https://github.com/Akrambes/mindwire/issues). Look through the zip before you attach it.
