# 5.11.3

- Replace bundled Korean–Korean STDICT with Korean–English KRDICT EN.
- Keep KRDICT VI removed; Japanese and Chinese dictionaries are unchanged.

# 5.11.2

- Remove bundled KRDICT VI data; Korean lookup uses STDICT.
- Shorten installation and usage READMEs.

# Changelog

## 5.11.0 Embedded Windows Application — 2026-11-27

- Replace the faulty 7-Zip SFX/PowerShell wrapper with a genuine PyInstaller
  x64 application containing CPython 3.12.10, Tcl/Tk and its Python dependencies.
  The release ZIP still contains exactly one Point-Translate.exe.
- Separate immutable bundled resources from persistent per-user settings,
  dictionary data and Chrome profiles. Verify the compressed bundled SQLite
  before atomically updating the persistent cache. Preserve custom dictionaries.
- Open Controls independently of OCR availability. Add localized component
  status, OCR retry and a Snipping Tool Store link instead of exiting silently.
- Use the same application for the pause guardian with redirected Unicode
  streams; reuse the bundled Node for Playwright. Keep Ctrl+C and hold-3 copy.
- Replace the SFX fixture with checks of the actual embedded Python/DLL/bytecode
  bundle. Native Windows execution remains unverified in this environment.

## 5.10.0 Copy and Single Application — 2026-11-27

- Ctrl+C copies the exact highlighted surface text; let ordinary Ctrl+C pass
  through when nothing is highlighted or when Controls/dictionary editing has focus.
  Suppress both C events only for handled copies so the foreground app cannot
  replace the copied text. Preserve key-up state even when pynput raises its
  suppression exception.
- Add a configurable hold-to-collect-and-copy action, default 3. Release copies
  the selected text without calling DeepL. Reuse translate-selection ordering,
  duplicate/overlap removal and Japanese/Chinese spacing. Move fresh-install OCR
  refresh to F7 and preserve existing saved bindings when adding the new action.
- Transfer Unicode text to the native Windows clipboard on the UI thread, with
  ownership transfer, bounded busy retries and localized success/error feedback.
- Make the Windows ZIP contain exactly one real Windows application,
  Point-Translate.exe, using the public-domain LZMA SDK SFX module. First launch
  prepares persistent app files and checks/installs external Python/Chrome/OCR
  prerequisites. It is a self-extracting launcher, not a bundled Python/Chrome runtime.
- Preserve settings, the custom SQLite dictionary and the Chrome session during
  application updates. Start the dedicated DeepL browser from the application.


## 5.9.0 Multilingual UI — 2026-11-27

- Rename project files and the vendor directory to dictionary/engine names;
  update Python imports, JS imports, launchers, build tools and test references.
  Preserve the original upstream core files, provenance and license notices.
- Add English (fresh-install default), Vietnamese, Japanese, Simplified Chinese,
  Korean, Spanish, French and German interfaces. Persist the selected UI language
  separately and refresh existing Controls/dictionary widgets without losing
  unsaved key edits or interrupting background imports.
- Translate dictionary search/import controls, inventory headings, progress,
  pause controls and lookup status text. Keep dictionary contents and DeepL
  source/target choices independent of the interface language.
- Replace stale documentation with current dictionary import, full-result viewer,
  hotkey, pause, setup and upgrade instructions. Correct the UI's unsupported
  claim of 33 bundled dictionaries: this input package contains four.
- Document dictionary segmentation for Japanese/Chinese/Korean only, and the
  OCR/whitespace fallback and unsupported Vietnamese compound-word recognition.
- Repair full dictionary views when a candidate has no usable reading; route
  Han-character requests to the original engine instead of rejecting them.
- Restore alternate dictionary reading candidates in the popup. The input
  package already failed its existing ambiguous-reading regression before edits.
- Produce clean source and Windows launcher ZIPs, excluding personal settings,
  browser profiles, custom database/WAL files and Python caches.

## 5.5.0 Original Yomitan Core — 2026-11-25

- Replace the Python transform port and custom greedy whole-line matcher with
  the unmodified Yomitan Translator and its complete import closure, pinned at
  ce1b1bffa0e8819716317f3717932a7fe91e8d52. Keep original candidate order,
  preprocessing, POS validation and dictionary-provided redirects.
- Start each CJK lookup at the OCR character under the pointer, and project
  Yomitan's returned source length onto the existing highlight renderer.
- Preserve original term-bank fields in SQLite; do not conflate kana scripts,
  add artificial written-form scores, or discard structured/redirect definitions.
- Bundle a checksum-verified portable Node.js 24.22.3 Windows x64 runtime.
  Queue hover lookups outside Tk; reuse dictionary matches, restart a failed
  worker, and retain fresh DeepL requests for every translation.
- Keep the established hiragana/romaji display, F9 process pause and original
  OneOCR/capture/highlight functions. Show other dictionary candidates too.
- Validate complete ordered engine output against upstream IndexedDB, seeded
  independently from the original archives; see TESTING.md for measured results.
- Contextual ambiguities present in upstream Yomitan remain explicitly documented.
  Windows/game compatibility still requires native validation.

## 5.4.1 CJK Readings — 2026-11-25

- Show Japanese hiragana and romaji immediately on lookup, above the dictionary
  meaning and fresh DeepL result; also support collected Japanese words.
- Derive readings from the matched dictionary entry and visible kana endings,
  including common 来る variants. Unknown kanji readings remain unavailable.
- Add local kana conversion based on Yomitan's bundled map, with readable
  Hepburn-style spellings, nasal separation, small tsu and long-vowel handling.
- Add no runtime packages or network requests for pronunciation.
- All 46 automated tests pass, including the existing 2,042-source transform
  parity check. Native Windows UI validation remains pending.

## 5.4.0 CJK — 2026-11-25

- Retain OneOCR, the original Latin word path, highlight drawing and screen capture.
- Add local longest-prefix dictionary matching plus the actual Yomitan Japanese
  and Korean transform/part-of-speech rules; Chinese uses dictionary matching.
- Bundle Jitendex, KRDICT Vietnamese, STDICT and CC-CEDICT with a prebuilt
  memory-mapped word index and compressed, deduplicated definitions.
- Map surface spans (including conjugations) back to native word boxes;
  support horizontal/vertical text, OCR-inserted spaces and mixed lines.
- Show dictionary definitions immediately; request fresh DeepL output on every
  lookup. Remove translation database reads/writes and repeated-request sharing.
- Add configurable F9 process pause/resume, an independent restore guardian,
  named target controls and saved reading language selection.
- Preserve old key bindings, including an existing F9 assignment.
- Validate the transform port against 2,042 original Yomitan source-string cases.
  Native Windows/OneOCR/DeepL/Elden Ring verification remains pending.

## Point & Translate — 2026-11-09

- Renamed the app to Point & Translate. Run `Start_Point_And_Translate.bat`
  to launch `point_and_translate.py`.
- Updated both READMEs to explain how to look up unfamiliar words while
  learning a language through games and visual novels.

## 5.3.3 Simple — 2026-11-08

- Renamed the application to `hover_dict.py` so the filename does not carry an
  outdated version. Both BAT entry points use the new filename.
- Centralised the displayed app version in `APP_VERSION`.
- Added the MIT license for Hover Dict, with dependency and engine licensing
  scope explained in both READMEs.
- Updated English and Vietnamese instructions, removed obsolete GitHub
  publishing notes and documented upgrades from 5.3.2.
- Added an explicit native Windows testing checklist in `TESTING.md`.

Native Windows installation, GUI, OCR, keyboard hooks and game compatibility
still require manual testing. This release does not claim to fix HOI4.

## 5.3.2 Simple

Previous simple edition: one Python app, two BAT entry points, an English
key-binding window and Latin-alphabet OCR support.
