# How the text is cleaned

Every dictation goes through these steps, in this order. The first four are plain rules: instant, and they always give the same result.

| Step | Example | Setting under `postprocess` |
|---|---|---|
| Spoken punctuation and your own word fixes | "hello comma world" > "hello, world" | `inline_formatting`, `inline_formatting_replacements` |
| Fillers | "um, I think, uh, yes" > "I think, yes" | `strip_filler_words` |
| Repeats | "we have we have a call" > "we have a call" | `collapse_repeats` |
| First capital and final full stop | "see you there" > "See you there." | `capitalize_first`, `ensure_punctuation` |
| Self-corrections | "on Monday, sorry, Tuesday" > "on Tuesday" | `ollama.enabled` |

## Fillers

"um", "uh", "erm" and "hmm" are always removed. "like" and "you know" are usually real words, so they are removed only between two commas, as in "it was, like, late".

## Repeats

One to five words said twice in a row are kept once. Numbers are left alone, and so are words people double on purpose, such as "very very" and "no, no".

## Self-corrections

This step uses a small AI model that runs on your computer through Ollama.

1. The app looks for a cue: "sorry", "no", "I mean", "actually", "wait", "scratch that" or "or rather". Everyday uses, such as "I'm sorry for the delay", do not count. Without a cue, the model is not used at all.
2. The model sees only the 14 words before the cue and the 12 words after it, and suggests a corrected version.
3. The app compares the suggestion with what you said. It accepts a removal only when the removed part is a few words followed by a cue. When you start over with the same small word, as in "on Monday, sorry, on Tuesday", everything from the first "on" goes. Anything else the model dropped, added or reworded is ignored.

If the model is not in memory yet, this step is skipped and the model loads in the background. Loading also starts each time you start a recording, so it is usually ready when you finish speaking.

### Why the rules are this strict

An earlier version sent the whole text to the model and asked it to clean it. On a sample of real dictations, a 3-billion-parameter model dropped meaningful words in several of them, with no sign that anything was missing. Checking only the overall length and word overlap did not catch it. Comparing word by word, and accepting nothing but clear corrections, does.

The code is in [`text_postprocess.py`](../src/whisper_key/text_postprocess.py), and the tests are in [`tests`](../tests). To watch it work, use **Try the cleaning** on the home page of the app.
