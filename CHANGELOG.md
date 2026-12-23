# Changelog

## 0.17.1, 2026-12-23

- In apps where the text is only copied, such as terminals and code editors, the
  status display now says "Copied, ready to paste". It looked the same as typed text.
- After copying, Mindwire checks that the text is really on the clipboard and tries
  once more if another program took it.
- Fixed: a dictation that could not be typed or copied was lost. It is now kept in
  the history and under Recent in the tray menu.

## 0.17.0, 2026-12-23

- **New name: Mindwire.** It was called VoxZero until 0.16.0. Settings, words and
  history stay where they are.
- New logo and tray icon: a wire that carries your voice in and text out.
- Fixed: if you moved to another app while your text was being cleaned, the rule of
  the first app was used. A private app or a terminal could get the text typed in.

## 0.16.0, 2026-12-23

### Added
- **One window for everything**, opened by clicking the tray icon: home, history,
  words, rewrites, apps and settings. It replaces four separate windows and most
  editing of settings files.
- **See what was cut.** The history keeps what you said next to what was typed and
  strikes through the removed words.
- **Try the cleaning** on the home page explains every step, including what the
  language model suggested and what was accepted.
- **Change shortcuts by pressing them.** Taken and impossible combinations are refused.
- **Looks:** five accent colours, three styles and three sizes for the status
  display, dark and light theme.
- **App rules, rewrites, names and replacements** can be edited in the window. A
  rewrite can be tried on a sample first.
- **Speech models** can be downloaded from the settings.
- A switch to start with Windows, and one to turn the history off.
- `start.cmd --window` opens the window.

### Changed
- New status display: soft edges, a timer, and the number of words typed and cut.
  It is sharp on scaled screens and appears on the screen you are working on.
- New icon. It shows whether the app is ready, listening, thinking or paused.
- The tray menu went from about 25 entries to 10.
- Settings count right away. Only a few need a restart, and the window says which.
- Phrases that start over are recognised better: "on Monday, sorry, on Tuesday".
- `--cheat-sheet` is gone; the shortcuts are in the settings.

### Fixed
- Pausing the shortcuts, or changing one while the app ran, left it without any
  shortcuts until a restart.
- A name added from the command line was lost at the next save.
- After changing the microphone, the old one kept recording in the background.
- Switching to the "dictation" mode silently changed the speech model.
- Repeated words with a curly apostrophe ("let’s let’s") were not removed.
- Rewriting a long text could drop its beginning.
- Exit and Restart now shut the app down properly instead of cutting it off.

## 0.15.0, 2026-12-22

First version of VoxZero, based on Whisper Local 0.15.0.
The [Whisper Local changelog](https://github.com/drajb/whisper-local/blob/main/CHANGELOG.md) has the history before that.

### Added
- **Self-corrections.** "on Monday, no, Wednesday" becomes "on Wednesday". A small
  local model suggests the fix, and the app accepts only removals.
- **Repeats.** Words or short phrases said twice in a row are kept once
  (`collapse_repeats`).
- **Press to start, press to stop** with one shortcut, including shortcuts that use
  Caps Lock, which goes back to how it was.
- **Single-key shortcuts** such as `right_control` for hold-to-talk.
- **`install.cmd` and `start.cmd`** for Windows, with offline mode by default.
- Ollama options `keep_alive`, `max_chars` and `options`.

### Changed
- New name, VoxZero, in the app and the docs.
- Voice commands are always hold-to-talk.
- The AI model is used only when a self-correction is heard. If it is not loaded,
  the text is delivered right away and the model loads in the background.
- Long recordings are transcribed in the background, so shortcuts keep working.
- New status pill at the bottom of the screen.
- Code editors no longer get a "programming" hint, which hurt normal sentences.

### Fixed
- AI rewriting did nothing while its shortcut was held down, because the held keys
  turned the app's own Ctrl+C into another shortcut.
- "like" and "you know" were removed even when they were real words.
- Saving any setting deleted the advanced Ollama options.
- Calls to Ollama were slowed down by the Windows proxy search.
