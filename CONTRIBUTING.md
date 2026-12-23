# Contributing

Ideas, bug reports and fixes are welcome. This is a personal project, so replies can take a while.

## Rules

- **Privacy first.** Nothing may send voice or text off the computer.
- **Never lose the user's words.** A change to the text clean-up needs a test that shows real words survive.
- **One change per pull request.**

## Work on the code

```
git clone https://github.com/Akrambes/mindwire.git
cd mindwire
install.cmd
scripts\python.cmd -m unittest tests.test_smoke tests.test_control_center
```

- `.\start.cmd --console` runs the app with live messages.
- `scripts\python.cmd scripts\verify_pipeline.py` checks speech to text without a microphone.
- [docs/project-index.md](docs/project-index.md) says what each file does.

If your change would help every Whisper Local user, consider sending it to [Whisper Local](https://github.com/drajb/whisper-local) too.

By contributing you agree that your code is shared under the [MIT license](LICENSE) and that you follow the [code of conduct](CODE_OF_CONDUCT.md).
