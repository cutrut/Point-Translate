# Testing Point & Translate 5.11.0 Embedded Application

## Validation for 5.11.0 — 2026-11-27

The automated suite covers dictionary parity at 768 cursor positions, eight
complete UI catalogs (116 messages), Ctrl+C and copy-only selection, Unicode
clipboard ownership, keyboard suppression and guardian suspend/resume recovery.
Additional tests check verified first-launch dictionary extraction, failed
update rollback and preservation of custom data.

The actual Windows artifact is inspected using PyInstaller's archive reader:
embedded x64 CPython/DLLs, standard-library bytecode, dynamic package imports,
Tcl/Tk assets, all three dictionaries, neutral filenames, no personal state,
no SFX/PowerShell/BAT/MSI startup wrapper and exactly one EXE in its release ZIP.
The builder checks every collected PE's x64 header and imported DLL dependencies.
**81/81 tests passed**, including the three actual EXE/ZIP inspections.
The bundle has 1,944 archive entries and 64 x64 PE components. A separate
round-trip check verifies every recorded bundled file digest and the complete
669,425,664-byte SQLite dictionary against its original manifest.

**Native Windows execution has not been verified.** The Linux environment's
Wine process aborts before Windows Python starts, so it provides no application
launch result. Static archive checks and Linux unit tests do not prove Windows
startup, live OCR, clipboard persistence, hooks, Chrome/DeepL or game behavior.
The reference meikipop.exe was inspected as a PyInstaller embedded-runtime
application; it was not treated as proof that this application runs.

The 5.10 release used a faulty 7-Zip self-extracting installer. Its earlier SFX
fixture passed structural checks but did not execute the application on Windows.
It is replaced by the embedded-runtime build in 5.11.

## Previous validation for 5.9.0 — 2026-11-27

- **61/61 Python tests passed**, Python 3.12.14 / Node 24.22.3 on Linux.
- Includes actual worker output against the retained independent reference at
  **768 cursor positions**, real custom ZIP imports and live worker reloads.
- All **8 catalogs / 104 message keys** have matching placeholders and format.
- Every upstream file still matches its recorded source SHA-256 after the
  vendor directory rename. First-party adapters have separate changes.

The incoming archive failed its pre-existing alternate-reading popup assertion
before any edits. This release restores that display without changing upstream
candidate order or engine files.

New checks cover eight complete UI catalogs and matching format placeholders,
English fallback for missing/invalid preferences, atomic language persistence,
failed-write recovery, live status-variable translation, and language settings
remaining independent of the OCR preference. Real ZIP import tests exercise a
worker reload, custom lookup results, frequency and Han-character results, duplicate rejection, malformed-bank
rollback, cancellation and language mismatch.

Tk status variables are exercised
with a real Tcl interpreter, but graphical widget rendering and the native
Windows checklist below remain unverified. Underlying technical errors may use
English even with another interface language selected.

## Automated release checks

From the application folder:

```bat
py -3.12 -m unittest discover -s tests -v
```

The suite covers real dictionary lookup through the Python/JS pipe, cursor
positions and glyph boundaries, horizontal/vertical geometry, OCR spacing,
Latin preservation, worker recovery, nonblocking hover, hiragana/romaji,
fresh DeepL requests, saved bindings and pause guardian behavior.

The original lookup engine is also compared with **upstream DictionaryDatabase
on IndexedDB**, using fake-indexeddb only to host that original browser API in
Node. The fixture is extracted independently from the original dictionary ZIPs,
including form-of redirect targets. It does not use the production SQLite to
construct the reference answers. Full ordered results are compared: match
lengths, all candidates, sources, definitions, tags and original scores.

```bat
py -3.12 split_assets.py --node tests\engine_parity.mjs
```

For development, install the test dependency first using `npm ci --prefix tests`
from the app folder, then run `python split_assets.py --node tests/engine_parity.mjs`.
This prepares the split database and resolves the bundled Windows Node runtime
automatically. A system Node runtime is used for Linux/macOS source development
when a native bundled runtime is absent.
The Python release suite also checks the worker's actual pipe output against
this report at all 768 cursor positions.

Historical 5.5.0 reference run on Linux, Python 3.12.14 / Node 24.22.3:

- **52 Python tests passed, including real pipe output at all cursor positions.**
- **768 cursor positions: 671 Japanese, 59 Korean, 38 Chinese; zero differences.**
- Japanese corpus: 11 original difficult passages, 753 characters. Includes
  deep conjugation, informal speech, administrative language, homographs,
  invented names, kana-only ambiguity and mixed script.
- Independent reference fixture: 3,271 term rows from all four source archives.
- Engine timings, excluding OCR/IPC/UI/DeepL: median 5.76 ms, p95 14.64 ms,
  maximum 32.59 ms on this run. These do not predict game-frame latency.
- `_get_ocr`, capture conversion/region/key, `_build_highlight`, `update_popup`
  and the Latin pixel-gap splitter remain AST-identical to 5.4.1.

Results: `tests/engine-parity-results.json`, `tests/cjk-cursor-cases.json`,
`tests/japanese-paragraphs.json`.
Reference reproduction: `node tests/engine_parity.mjs --keys KEYS.json`, then
`python tools/build_reference_fixture.py --downloads ARCHIVES --keys KEYS.json`.

Contextual accuracy is a different question. Original Yomitan/Jitendex can still
rank a greeting for `今日は`, the rare noun `説明し` in `説明した`, or `花` for
`はな` in `はならない`. The test establishes equivalent behavior, not perfect
Japanese sentence understanding. Unknown names and OCR interpolation can also
remain imperfect.

Native API operations and DeepL page controls are replaced with deterministic
fakes in platform-independent tests. **Windows UI, live OneOCR, Chrome/DeepL,
Windows Node executable and Elden Ring suspension are not yet run on Windows.**

## Record the test environment

- Test date:
- Windows edition, version and build:
- Python version and architecture (requires 3.12 x64):
- Chrome version:
- Snipping Tool version / source of the matching engine files:
- Source and target translation languages:
- Installation path:
- Fresh installation or upgrade:

## Application startup and upgrade on native Windows

- [ ] In a clean user profile without Python installed, extract the release ZIP.
  It contains only Point-Translate.exe. Double-click it and confirm Controls opens.
- [ ] Repeat from a path containing spaces, Vietnamese characters and an ampersand.
- [ ] First launch verifies/unpacks the offline dictionary; second launch reuses it.
- [ ] Without matching OCR engine files, Controls and manual dictionary still open,
  Components explains the missing OCR, and Retry works after installing the engine.
- [ ] Upgrade by replacing the EXE; saved keys, UI language, custom dictionaries
  and Chrome profile remain in %LOCALAPPDATA%\PointTranslate\app.
- [ ] Close or crash the main app while a target is paused; the guardian restores it.
- [ ] Record native Windows build, OCR engine version, Chrome and feature results.

## Controls and OCR

- [ ] `Start_Point_And_Translate.bat settings` opens the English Controls window
  without starting OCR or opening Chrome.
- [ ] Click a binding button, press and release a key, then Save. The binding
  works after returning to the reading app and survives a restart.
- [ ] A duplicate binding is rejected; clicking the button again or leaving
  the window cancels capture without leaving a key stuck.
- [ ] Try punctuation, left/right modifiers, a numpad key and a function key
  present on the keyboard. Record the keys actually tested.
- [ ] Defaults then Save restores the documented bindings. Hotkeys pause
  while Controls has focus except the resume key; Minimise keeps the app running and X exits.
- [ ] In a desktop app displaying Latin-alphabet text, moving over a word
  highlights it. `2` captures the current text; `F7` refreshes OCR; Ctrl+C copies the highlight and holding `3` collects text to copy on release.
- [ ] Hold `1`, sweep across words and release: the selected phrase is sent
  for translation. If Pause is assigned to a hold action, test tap-to-start
  and tap-to-stop separately.
- [ ] F8 toggles the virtual pointer; mouse movement and Left Alt + arrows
  position it. Esc exits from the reading app without leaving the overlay.

## DeepL and games

- [ ] Launch normally. The dedicated Chrome window is ready, any verification
  is completed manually and the selected source/target languages are correct.
- [ ] Translate a new short sentence and confirm that the returned translation
  appears beside the selected text. Repeat it and verify a fresh request; change
  the target language and repeat the same source to confirm no old result returns.
- [ ] Close the dedicated Chrome window and try a new lookup. Record the
  displayed error and whether restarting the launcher restores translation.
- [ ] Test each target game individually, recording its version, display mode
  and whether it runs elevated. Try Borderless Windowed if needed. Verify
  capture, hooks, overlay and virtual pointer separately.

| Game/app and version | Display mode | Capture | Keys | Overlay | Virtual pointer | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| Not yet tested | — | — | — | — | — | — |

HOI4 is a known incompatibility; do not list it as working without a verified
fix and a recorded native test.

For a demo, record the actual Windows app: point at a word, press the lookup
key and show the returned translation. Use the recording only after checking
that the full lookup flow worked.

## New CJK and process-pause checks on Windows

- [ ] Japanese `寿司を食べました。`: hover over each part and verify a separate
  `食べました` box, with the dictionary lemma `食べる` on lookup.
- [ ] Korean `밥을 먹었습니다`: verify the verb covers the inflected surface
  and KRDICT EN shows English definitions, including the eating sense of `먹다`.
- [ ] Korean `학교` and `사랑`: verify the preview/full dictionary show English
  meanings such as `school` and `love`, with no bundled STDICT or KRDICT VI.
- [ ] Chinese `我们今天学习中文。` and `我們今天學習中文。`: verify both scripts.
- [ ] Test a line with native per-character boxes and one single wide OCR box.
  Record interpolation error in the second case; do not call it exact geometry.
- [ ] Explicitly select Japanese for a Han-only menu. Verify that the choice
  persists and the existing DeepL source/target selection remains independent.
- [ ] Run `py -3.12 tools/windows_pause_smoke.py`. It creates a disposable
  heartbeat process and checks real pause/resume plus guardian recovery after
  its owner exits without cleanup. It does not touch an existing game.
- [ ] In a target game, press the configured pause key, verify that its simulation
  stops, and use OCR/lookups while paused. Alt-Tab and resume with the same key.
- [ ] Pause, close Point & Translate normally, and verify the game resumes.
- [ ] Pause a disposable test program and terminate only the main translator;
  verify guardian recovery. Do not terminate the guardian in this check.
- [ ] If Windows denies process access, verify an error appears without claiming
  the game is paused. Record native tests separately for each game/anti-cheat mode.

## Recorded validation — 2026-11-25

- Python 3.12 / Linux: **46/46 unit/integration tests passed**.
- Original-JS transform parity: **2,042/2,042 distinct source strings matched**
  by their complete reachable text/POS state sets.
- Original OneOCR initialization, screen capture, highlight/popup/pointer drawing
  functions were compared to the uploaded 5.3.3 source using Python AST and match.
- Python compilation/import and CLI help passed. Both BAT files retain CRLF.
- The native Windows pause smoke check is provided, **not executed here**.
- Actual OneOCR recognition, live DeepL page interaction, Windows keyboard hooks
  and Elden Ring process suspension remain **unverified in this environment**.

Japanese pronunciation checks include actual dictionary entries, inflected surface
forms, common 来る variants, small tsu, long vowels, nasal separation, half-width
kana, local popup readings before/after DeepL, collected words and unknown readings.
On Windows, verify the two reading lines are legible beside a Japanese word and
remain present after its translation returns.


## Interface language checks on Windows

- [ ] On a clean folder with no `ui_settings.json`, Controls starts in English
  even if Windows uses another display language.
- [ ] Switch through all eight interface languages; inspect all Controls tabs
  and the offline dictionary window, including inventory headings and buttons.
- [ ] Edit a key without saving, change interface language, then confirm the
  edited key remains and Save still applies it.
- [ ] Select Japanese recognition and a different DeepL target language; change
  interface language and confirm neither choice changes.
- [ ] Search a word and import a test ZIP while switching UI languages. Confirm
  the operation completes once and existing dictionary state remains intact.
- [ ] Restart after selecting a language; the selection persists. Remove the
  preference file with the app closed; the next launch uses English.
- [ ] Check long French/German labels and CJK glyphs at the Windows display
  scaling in use; record any clipping or missing font glyphs.


## New copy / single-application checks on Windows

- [ ] The release ZIP lists exactly one entry, `Point-Translate.exe`. Extract
  and run it on a clean Windows x64 user without manually running a BAT file.
- [ ] Test first setup with/without existing Python 3.12, Chrome and OneOCR.
  Verify actual errors and retry, and that the app does not report readiness early.
- [ ] Launch again, and upgrade with changed key/UI preferences and a custom
  dictionary. They must survive, including the DeepL Chrome session.
- [ ] Ctrl+C over a Japanese/Chinese/Korean/Latin highlight copies its exact
  visible text; paste it in Notepad, including after closing Point & Translate.
- [ ] Ctrl+C without a highlight, and in Controls/dictionary entries, performs
  the foreground application's normal copy. Plain C still works after a copy.
- [ ] Hold the configured copy-sweep key, select words and release. Paste the
  phrase; observe that Chrome receives no translation request. Test mixed lines,
  duplicate passes and Japanese/Chinese spacing.
- [ ] Remap copy sweep to another key and to Pause; exercise tap-to-start/stop.
  Check old saved bindings that already occupy 3.
