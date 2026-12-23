Mindwire: local speech-to-text with global hotkeys, based on https://github.com/drajb/whisper-local

@docs/project-index.md
@docs/platform-abstraction.md

- Tests: `scripts\python.cmd -m unittest tests.test_smoke tests.test_control_center`
- Ask the user for a real dictation test before committing
- Prefer elegant code that is modular and consistent
- Use explicit variable and function names
- Start every module with a 2-4 line header comment. Comment non-trivial functions with why, not what
- Text clean-up may never lose, add or change the user's words, except a clear self-correction
- No backward compatibility: break old formats freely
