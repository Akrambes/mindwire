# Project index

What each file does. The Python package is still called `whisper_key`, and settings live in `%APPDATA%\whisperkey`, as in the original project.

- Start here: `state_manager.py` coordinates all components workflow

## Component Architecture

| Component | File | Primary Responsibility | Key Technologies |
|-----------|------|----------------------|------------------|
| **Entry Point** | `main.py` | Component initialization, signal handling | logging, threading |
| **State Coordination** | `state_manager.py` | Component orchestration & workflow | threading, logging |
| **Audio Capture** | `audio_recorder.py` | Microphone recording & audio buffering | sounddevice, numpy |
| **Audio Feedback** | `audio_feedback.py` | Recording event sound notifications | playsound3 |
| **Speech Recognition** | `whisper_engine.py` | Audio transcription using AI | faster-whisper |
| **Model Management** | `model_registry.py` | Whisper model registry & cache detection | faster-whisper |
| **Voice Activity Detection** | `voice_activity_detection.py` | Continuous VAD monitoring & silence detection | ten-vad, threading |
| **Clipboard Operations** | `clipboard_manager.py` | Text copying & auto-paste functionality | pyperclip, ctypes SendInput (Win), Quartz (Mac) |
| **Hotkey Detection** | `hotkey_listener.py` | Global hotkey monitoring | global-hotkeys (Win), NSEvent (Mac) |
| **Configuration** | `config_manager.py` | YAML settings management & validation | ruamel.yaml |
| **System Integration** | `system_tray.py` | System tray icon & menu interface | pystray, Pillow |
| **Instance Management** | `instance_manager.py` | Single instance enforcement | win32event (Win), fcntl (Mac) |
| **Voice Commands** | `voice_commands.py` | Trigger matching & command execution | subprocess |
| **Platform Abstraction** | `platform/` | OS-specific implementations | pywin32 (Win), pyobjc (Mac) |
| **GPU Onboarding** | `onboarding.py` | GPU setup prompt & package installation | subprocess |
| **Hardware Detection** | `hardware_detection.py` | Platform GPU detection wrapper | - |
| **Terminal UI** | `terminal_ui.py` | Interactive terminal prompts | - |
| **Utilities** | `utils.py` | Common utility functions | - |
| **Diagnostics** | `doctor.py` | `--doctor` health checks across all subsystems | - |
| **Self-Test** | `selftest.py` | `--selftest` automated mic/model/transcribe/clipboard check | sounddevice |
| **Log Bundler** | `bundle_logs.py` | `--bundle-logs` redacted diagnostic zip for bug reports | zipfile, re |
| **Local API Server** | `local_server.py` | `--serve` OpenAI-compatible Whisper HTTP endpoint | http.server |
| **App Window** | `control_center/` | Home, history, words, rewrites, apps, settings: `api.py` (work), `server.py` (local web server), `web/` (page), `settings_schema.py` (what may be changed) | http.server, HTML |
| **Live Settings** | `live_settings.py` | Applies a saved setting to the running app | - |
| **History Data** | `transcript_log.py` | Reads, writes and deletes past dictations | json |
| **Spoken vs Typed** | `text_diff.py` | Which words the clean-up removed | difflib |
| **Status Display** | `level_overlay.py` + `overlay_render.py` | What to show and when + drawing one frame | Pillow |
| **Look** | `theme.py`, `brand.py` | Colours, logo and tray icons | Pillow |
| **First Run** | `first_run.py` | Remembers if the window was shown once | - |
| **Model Downloads** | `model_downloads.py` | Fetches a speech model in its own process | faster-whisper |
| **Ollama Status** | `ollama.py` | Which language models exist and are loaded | urllib |
| **Fallback Window** | `fallback_window.py` | Capture window when no text field is focused | tkinter |
| **Transforms** | `transforms.py` | Wispr-style AI text transforms via Ollama | ruamel.yaml |
| **Dictionary** | `dictionary.py` | Hotword add/remove/list from the command line | ruamel.yaml |
| **Profiles** | `profiles.py` | Dictation/Chat/Code/Notes/Translate presets | ruamel.yaml |
| **Per-App Rules** | `app_rules.py` | Foreground-app-specific behaviour overrides | ruamel.yaml |
| **Text Clean-up** | `text_postprocess.py` | Fillers, repeats, names, self-corrections ([details](text-cleanup.md)) | urllib |
| **Streaming** | `streaming_manager.py` + `streaming_recognizer.py` | Real-time partial transcription (experimental) | sherpa-onnx |
| **Noise Suppression** | `noise_suppression.py` | Optional spectral-gating noise reduction | noisereduce |
| **Stats** | `stats.py` | Usage stats, streaks, daily summary | json |
| **Audit Log** | `audit_log.py` | Optional append-only delivery audit trail | - |
| **Update Check** | `update_check.py` | Opt-in daily GitHub release check | urllib |
| **Settings I/O** | `settings_io.py` | `--export-settings` / `--import-settings` | shutil |
| **Vocab Import** | `vocab_import.py` | `--import-vocab` hotword mining from a folder | - |
| **Setup Wizard** | `setup_wizard.py` | `--setup` interactive first-time configuration | - |
| **Autostart** | `autostart.py` | Opt-in launch-on-login (Windows Run key / macOS LaunchAgent) | winreg |
| **Console Welcome** | `onboarding_tutorial.py` | One-time first-launch console welcome banner | - |
| **Whisper.cpp Backend** | `whisper_engine_cpp.py` | Opt-in `whisper_cpp` backend mirroring WhisperEngine's API | pywhispercpp |
| **Foreground App** | `platform/*/foreground.py` | Detects the active window/app for per-app rules | pywin32 / pyobjc |
| **Window Helpers** | `platform/*/app_window.py`, `overlay_window.py`, `key_capture.py` | Open the app window, show the status display, record a shortcut | pywin32, ctypes |
| **Console Control** | `platform/windows/console.py` | Show/hide/own the console window (pyapp builds) | ctypes |

## Outside the app

| Path | What it is |
|---|---|
| `install.cmd`, `scripts/install.ps1` | Install Python and all packages into `runtime/`, download models, create settings |
| `start.cmd`, `scripts/run.cmd`, `scripts/launch_hidden.vbs` | Start the app, hidden or in a window |
| `scripts/python.cmd` | Run the project's own Python |
| `scripts/verify_pipeline.py` | Check speech to text without a microphone |
| `config/settings.example.yaml` | Starting settings |
| `tests/` | Automated tests |
