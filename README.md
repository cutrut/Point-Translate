# Point & Translate 5.11.0

Point at on-screen text and press **2** to look it up beside the pointer.
Use it in games, visual novels, menus and other Windows applications where text
cannot be selected. OneOCR reads the screen locally. Bundled dictionaries provide
offline word recognition for **Japanese, Chinese and Korean**; DeepL provides
online translation in a separate Chrome window.

[Tiếng Việt](README.vi.md) · [Changes](CHANGELOG.md) · [Testing](TESTING.md)

## Supported languages and word boundaries

| Source text | How words are selected | Support and limitations |
| --- | --- | --- |
| Japanese | Dictionary lookup with Japanese inflection rules | Hiragana and romaji appear with the local definition. Ambiguous readings and unknown names may still be wrong. |
| Chinese, simplified and traditional | Dictionary matching | Select Chinese explicitly for ambiguous text containing only Han characters. |
| Korean | Dictionary lookup with Korean inflection rules | Supports the bundled Korean dictionaries, including Korean–Vietnamese definitions. |
| Other languages, including English and Vietnamese | Native OCR word boxes and whitespace-based splitting | Basic text selection and DeepL requests remain available, but these languages have no dictionary-based word recognition in this app. |

**Dictionary-based word recognition is supported only for Japanese, Chinese and
Korean.** It does not imply support for every language that DeepL can translate.
For other languages, the app treats OCR words / spaces as boundaries rather than
analysing vocabulary or sentence meaning.

**Vietnamese compound words are not recognised automatically.** Spaces in
Vietnamese can separate syllables of the same word: hovering over `học sinh` may
select `học` or `sinh`, rather than the entire compound. This means automatic
whole-word lookup does not work reliably for Vietnamese. Similar limitations
apply to compounds and phrases in other languages that span spaces. Hold **1**
and sweep across the desired pieces to translate a larger selection manually.
Hold **3** and sweep to copy the selection instead, without a DeepL request.
Changing the interface language to Vietnamese does not add Vietnamese segmentation.

Choose **Auto / Japanese / Korean / Chinese** in **Controls → Reading**. Auto uses
kana and Hangul as evidence. Select the language manually for a Han-only menu if
Auto chooses incorrectly. The game’s source language, interface language and
DeepL’s source/target languages are independent settings.

The local engine uses the original upstream Yomitan Translator. Its files have
project-neutral names (`dictionary_bridge.py`, `dictionary_worker.mjs`,
`dictionary_database.mjs`, `vendor/dictionary_engine/`); attribution and original
licenses remain in [THIRD_PARTY.md](THIRD_PARTY.md) and `licenses/`.
The dictionary core has not been rewritten or re-ranked.

## Included dictionaries and offline lookup

This package contains **four** dictionaries and their prebuilt SQLite database:

| Dictionary | Language | Term rows |
| --- | --- | ---: |
| Jitendex | Japanese | 437,367 |
| KRDICT VI | Korean → Vietnamese | 91,481 |
| STDICT | Korean | 850,429 |
| CC-CEDICT | Chinese | 203,537 |

Counts include spelling and reading variants, not unique vocabulary items.
The database is approximately 669 MB before ZIP compression. The Windows ZIP
also bundles Node.js; no browser extension or separate Node installation is
needed. The Windows application also embeds CPython and its Python packages.
Chrome and a matching local OneOCR engine are needed for their respective features.

On lookup, a local dictionary preview appears before the fresh DeepL result.
Japanese readings preserve visible inflections, such as
`学校 → がっこう → gakkou` and `食べました → たべました → tabemashita`.
Unknown kanji readings are left unavailable. Other candidates remain in the
engine’s original order. Dictionary results are not semantic sentence parsing:
`今日は` can prefer the greeting, and rare headwords can outrank an intended verb.
Moving within a resolved word reuses its span; ambiguous or unknown text can
still produce incorrect boundaries. OCR geometry is interpolated inside a
single wide native OCR box, so its character positions are estimates.

Open **Controls → Reading → Dictionaries** to:

- Search offline and scroll through full meanings and sources.
- View installed dictionary names and entry counts.
- Add Japanese, Chinese or Korean **Yomitan/Yomichan v3 ZIP dictionaries** without
  extracting them. Select their source language and optionally prioritise them.
- Cancel an unfinished import. Imports are transactional; existing dictionaries
  remain installed if an import fails or is cancelled.

Term banks, structured text definitions, frequency/reading metadata, tags and
Han-character banks are supported. Embedded dictionary pictures and audio are
not rendered. The app rejects duplicate titles and unsupported or malformed
archives. Large imports run in the background. A successful import is normally
applied immediately; if the worker cannot reload, the window asks for a restart.
Custom dictionaries are stored separately in `data/custom.sqlite3`.

## Windows release: one application

The release ZIP contains exactly **one file: `Point-Translate.exe`**.
Extract it and double-click it on Windows 10/11 x64. The application contains
**CPython 3.12.10, Tcl/Tk, the Python packages, Node and all four dictionaries**.
You do not need Python installed, a BAT launcher, pip or a PowerShell installer.

A preparation window appears while the offline dictionary is unpacked on the
first launch. Writable data is kept in `%LOCALAPPDATA%\PointTranslate\app`;
updates preserve hotkeys, interface language, custom dictionaries and the browser
profile. Temporary runtime files are managed by the application bundle.

The Controls window opens independently of OCR and Chrome. OCR reuses the matching
`oneocr.dll`, `oneocr.onemodel` and `onnxruntime.dll` from your local Snipping Tool
or `%USERPROFILE%\.config\oneocr`. If unavailable, **Components** explains the
problem and provides **Retry OCR** and a Snipping Tool Store button. The local
dictionary window remains available. These Microsoft OCR files and Chrome are
not embedded. For DeepL, install Chrome and keep its dedicated window open;
complete any verification and choose the translation languages there.

This release replaces the faulty 5.10 self-extracting installer. It uses a
PyInstaller application bootloader with an embedded Python runtime.
**Native Windows startup, hooks and OCR still require Windows verification**;
archive checks on Linux do not establish that the EXE runs on a particular PC.

### Running or developing from source

The separate full-source ZIP includes the original launchers and development
files. Extract the whole source tree, then run:

```bat
Check_And_Install.bat
Start_Point_And_Translate.bat
```

For settings without OCR, use `Start_Point_And_Translate.bat settings`.
For manual packages, use `py -3.12 -m pip install --user -r requirements.txt`.
Build inputs and the reproducible one-file build command are in
[tools/WINDOWS_BUILD.md](tools/WINDOWS_BUILD.md).

## Interface languages

**English is the default on a fresh installation**, regardless of the Windows
locale. Use the **Interface language** selector at the top of Controls:

English · Tiếng Việt · 日本語 · 简体中文 · 한국어 · Español · Français · Deutsch

The choice is saved in `ui_settings.json`. Controls, dictionary windows, labels
and status messages update without restarting or discarding unsaved key edits.
Changing UI language does not alter dictionary definitions, OCR language choice,
or the translation languages selected in DeepL. Technical diagnostics and
underlying system errors may appear in English.

## Default controls

| Key / action | Result |
| --- | --- |
| Move the pointer over text | Highlight the recognised word |
| **2** | Look up and translate the word |
| Hold **1**, sweep across words, then release | Translate the collected selection |
| **Ctrl+C** | Copy the currently highlighted word |
| Hold **3**, sweep across words, then release | Copy the collected selection without translating |
| **F7** | Refresh screen OCR |
| **F8** | Toggle the separate virtual pointer |
| Left **Alt** + arrows | Nudge the virtual pointer |
| **F9** | Pause / resume the foreground application |
| **Esc** | Exit Point & Translate |

**Ctrl+C copies the exact on-screen text**, not the dictionary lemma, reading or
translation. It only handles the shortcut when a word is highlighted. With no
highlight, and while editing the app’s Controls/dictionary windows, normal Ctrl+C
is left to the foreground application. A brief confirmation appears after copying.
The copy-only sweep uses the same ordering, deduplication and CJK joining as the
translate sweep. It never sends that selection to DeepL.

The new **copy sweep** action is configurable in Controls. Existing saved keys
are preserved. If a saved binding already occupies `3`, the new action receives
an unused key; inspect Controls or choose Defaults then Save to use the new layout.

Change bindings in **Actions** or **Pointer**. Click a binding button, press and
release the new key, then click **Save**. Click again or switch windows to cancel
capture. Each action accepts one key, and keys cannot be shared between actions.
Hotkeys pause while Controls has focus, except resuming an already paused app.
**Minimise** keeps the app running; closing Controls exits. If `Pause` is assigned
to a hold action, tap once to start and again to stop.

The virtual pointer is useful when a game hides or locks its own mouse cursor.
The game keeps control of its native cursor and camera.

**F9 pauses one Windows process**, not a process tree or an online server.
Press it again to resume that same process, including after Alt-Tab. A separate
guardian resumes it on normal app shutdown or unexpected owner exit. Windows or
anti-cheat restrictions can deny access; failures are shown in Controls / CMD.
Compatibility must be tested for each game. Elden Ring pause support has not
been validated on Windows in this release.

## Upgrade and saved files

Close the old app before upgrading. For the one-EXE release, user settings and custom dictionaries in
`%LOCALAPPDATA%\PointTranslate\app` are preserved. To migrate from a source/BAT
installation, run the EXE once, close it, then copy your
`keybindings.json`, `word_settings.json`, `ui_settings.json`, `BotChromeProfile/`
and `data/custom.sqlite3` from the closed old app into that working folder if you want to keep them.
The executable payload contains no personal configuration, browser profile or custom
dictionary database. Do not overwrite your custom database with another one.
When moving a custom database, close the old app first so SQLite can finish its
WAL writes. The old translation cache is no longer used.

- `keybindings.json`: hotkeys.
- `word_settings.json`: Japanese / Korean / Chinese recognition preference.
- `ui_settings.json`: interface language; absent means English.
- `BotChromeProfile/`: the dedicated DeepL Chrome session.
- `data/cjk.sqlite3`: bundled dictionaries.
- `data/custom.sqlite3`: dictionaries you import yourself.

Dictionary matches may be reused locally for responsiveness. **DeepL translations
are never stored or reused:** each lookup clears old input/output and submits a
fresh request. Only translation requests send selected text to DeepL. **Ctrl+C and the copy-only
sweep keep text local.** Screen OCR and dictionaries run locally.

## Troubleshooting and test status

- **Application startup fails:** details are saved to
  `%LOCALAPPDATA%\PointTranslate\app\startup-error.log`. The EXE contains Python.
  Source-mode setup errors are reported in the CMD window.
- **OneOCR engine files are missing:** the checker looks in Snipping Tool and
  may request Microsoft Store installation/update. For manual setup, put a
  matching x64 set of `oneocr.dll`, `oneocr.onemodel` and `onnxruntime.dll` in
  `%USERPROFILE%\.config\oneocr\`, then use **Components → Retry OCR** in the app.
- **Missing module / worker / translations:** reopen the EXE to restore missing
  core files. For source mode, extract the complete source archive.
- **DeepL is stuck:** check its Chrome window, verification and translation
  language choices. Old output is discarded if the page cannot clear it.
- **No overlay in a game:** try Borderless Windowed. **Hearts of Iron IV (HOI4)
  is a known incompatibility.** Do not assume every game supports the overlay.
- **Word boundaries look wrong:** check OCR quality and the Reading setting.
  Vietnamese compounds and other spaced phrases have the limitation described
  above; adding CJK dictionaries does not enable those languages.

See [TESTING.md](TESTING.md) for automated results and the native Windows checklist.
Windows keyboard hooks, live OneOCR, Chrome/DeepL and game compatibility still
require native Windows testing; a passed code test does not establish them.

## Source and licenses

The full source archive includes the application data/runtime plus development tools
and tests. Python: `py -3.12 -m unittest discover -s tests -v`.
For the independent JS reference comparison, run `npm ci --prefix tests`, then
`runtime\node.exe tests\engine_parity.mjs`.

GPL-3.0-or-later; original MIT notice and third-party licenses are retained.
See [LICENSE](LICENSE) and [THIRD_PARTY.md](THIRD_PARTY.md).
