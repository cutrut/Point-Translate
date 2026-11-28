# Third-party sources and licenses

## Application and Yomitan

The original Point & Translate code carries the MIT notice retained in
`licenses/PointTranslate-original-MIT.txt`. This integrated distribution uses
GPL-3.0-or-later because it includes Yomitan-derived transformation code and data.
See `LICENSE` and `licenses/Dictionary-Engine-GPL-3.0.txt`.

- Source: <https://github.com/yomidevs/yomitan>, retrieved 2026-11-25.
- Copyright (C) 2024–2026 Yomitan Authors.
- The unmodified Translator, transformer, text processors, language descriptors,
  supporting utilities and DictionaryDatabase code are in `vendor/dictionary_engine/js/`.
- Pinned source: `ce1b1bffa0e8819716317f3717932a7fe91e8d52`.
- Exact hashes and original npm lock are included in `vendor/dictionary_engine/`.
- `dictionary_database.mjs` changes the storage transport to SQLite by overriding
  bulk reads only. The upstream query predicates and row conversions are retained.
- `dictionary_worker.mjs` hosts the original Translator; it does not rescore results.
- `cjk_words.py` maps native OCR character positions to returned source lengths
  and manages a bounded local dictionary cache. It contains no deinflection port.
- `japanese_reading.py` retains the existing display adapter for readable romaji
  and surface readings, including common irregular 来る forms. This display code
  is independent of lookup ranking. The original kana table is exported to
  `data/japanese-romaji.json`.
- Build the upstream libraries with `npm ci --ignore-scripts` and
  `npm run build:libs`, then run `python tools/vendor_dictionary_engine.py CHECKOUT
  --revision COMMIT`. Vendored JS files are copied without modification.
- The upstream import closure includes MIT-licensed Hangul.js 0.2.6,
  MIT-licensed kanji-processor 1.0.2, and MPL-2.0 @resvg/resvg-wasm. Their license
  notices are in `licenses/`; their built source is in `vendor/dictionary_engine/lib/`.
  The media/wasm renderer is not initialized by this application's term worker.
- Portable Node.js v24.22.3 is a separate runtime executable, distributed under
  its upstream licenses: `licenses/Node-LICENSE.txt`. Official download URL,
  archive digest and executable digest are in `runtime/SOURCE.json`.
  Rebuild with `python tools/bundle_node.py`.

## Bundled dictionary data

All four dictionaries were downloaded in genuine Yomitan term-bank format.
The shipped SQLite database contains indexed term-bank data, so users
do not have to import or download dictionaries at startup.

| Dictionary | Version | Original source | License |
| --- | --- | --- | --- |
| Jitendex | 2026.11.23.0 | <https://jitendex.org/>; <https://github.com/stephenmk/stephenmk.github.io/releases/tag/2026.11.23.0> | CC BY-SA 4.0, Stephen Kraus; includes EDRDG/JMdict and Tatoeba material as attributed upstream |
| KRDICT VI, no examples | krdict_ko-vi_0924; upstream build 2024-08-12 | National Institute of Korean Language, <https://krdict.korean.go.kr/vie/mainAction>; conversion by Lyroxide, <https://github.com/Lyroxide/yomitan-ko-dic/releases/tag/1.0.0> | CC BY-SA 2.0 KR |
| STDICT, no examples | stdict_0924; upstream build 2023-12-05 | National Institute of Korean Language, <https://stdict.korean.go.kr/main/main.do>; conversion by Lyroxide | CC BY-SA 2.0 KR |
| CC-CEDICT | data 2026-11-24, release 2026-11-25 | MDBG/CC-CEDICT contributors, <https://cc-cedict.org/wiki/>; conversion by MarvNC, <https://github.com/MarvNC/cc-cedict-yomitan/releases/tag/2026-11-25> | CC BY-SA 3.0 |

License texts and attribution references:

- <https://creativecommons.org/licenses/by-sa/4.0/legalcode>
- <https://creativecommons.org/licenses/by-sa/2.0/kr/legalcode>
- <https://creativecommons.org/licenses/by-sa/3.0/legalcode>
- <https://www.edrdg.org/edrdg/licence.html>
- <https://tatoeba.org/en/terms_of_use>
- <https://krdict.korean.go.kr/kor/kboardPolicy/copyRightTermsInfo>
- <https://stdict.korean.go.kr/join/copyrightPolicy.do>

Full upstream dictionary index metadata, attribution and original archive SHA-256
checksums are retained in `data/dictionary-manifest.json` and
`tools/dictionary_sources.json`.

Changes to dictionary data: lossless structured glossary JSON and a separate
plain-text display version are compressed/deduplicated. Images and ruby nodes
are omitted only in the display text. Expression, reading, tags, rules, score
and sequence are retained; empty readings fall back to expressions as in
Yomitan DictionaryImporter. Exact expression/reading/sequence indexes are added.
Dictionary-provided redirects remain available to the original engine.
The derived dictionary data retain their respective upstream share-alike terms.
To reproduce the data, install the Python requirements, then run:

```bat
py -3.12 tools/build_dictionaries.py --downloads dictionary-downloads --download
```

This downloads pinned archives and verifies their SHA-256 checksums. Dictionary
archives are not fetched during normal application use.

## Selection and performance references

- The official Yomitan dictionary list recommends Jitendex, KRDICT/STDICT and
  CC-CEDICT: <https://yomitan.wiki/dictionaries/>.
- Community setup guide: <https://learnjapanese.moe/yomichan/>.
- Community dictionary collection: <https://github.com/MarvNC/yomitan-dictionaries>.
- Community discussion of Jitendex/updates:
  <https://www.reddit.com/r/LearnJapanese/comments/1i970wk/>.
- Chinese CC-CEDICT sentence-mining experience:
  <https://www.reddit.com/r/ChineseLanguage/comments/1tmt4wb/>.
- meikipop architecture reference: <https://github.com/rtr46/meikipop>.
  Preprocessed local lookups, a small scan region, separate UI/OCR work and
  dropping superseded work informed the integration.

Frequency lists, encyclopedia dumps and additional overlapping dictionaries were
not needed to provide the bundled core word coverage. Bilingual/local definitions
are complemented by a fresh DeepL translation on each requested lookup.

## Other components

OneOCR, MSS, pynput, Pillow, NumPy, PyAutoGUI, Playwright retain
their own package licenses. OneOCR engine files and Chrome are installed by the
existing setup workflow and are not included in this source ZIP.

The pause feature uses Windows process handles, NtSuspendProcess/NtResumeProcess
and a separate guardian process. Microsoft describes process suspend/resume in
its PsSuspend tool documentation:
<https://learn.microsoft.com/en-us/sysinternals/downloads/pssuspend>.
The application calls the native APIs directly and does not redistribute PsTools.


## Windows embedded runtime

The Windows application uses the unmodified x64 windowed PyInstaller 6.22.3
bootloader, CPython 3.12.10 and its bundled Tcl/Tk and C extension DLLs.
`licenses/Python-LICENSE.txt` and `licenses/PyInstaller-COPYING.txt` retain their
licenses and the PyInstaller bootloader distribution exception. There is no
7-Zip SFX module or PowerShell startup installer in the application.

Pinned Windows wheel filenames/digests and official Python MSI digests are in
`runtime/WINDOWS-SOURCE.json`. Wheel metadata and their original license files
are retained inside the application. `runtime/WINDOWS-BUNDLE.json` inside the
EXE records every collected file's digest. The builder reads only official
Windows runtime inputs and Windows/pure-Python wheels; it does not collect
Linux extension libraries. Native execution testing is tracked in TESTING.md.
