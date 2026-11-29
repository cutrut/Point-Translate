# Validation — 5.11.3

- Replace bundled Korean–Korean STDICT with 91,481 Korean–English KRDICT EN term rows. KRDICT VI remains excluded.
- Rebuild the lossless database from all three pinned original Yomitan ZIPs, with regenerated internal row IDs.
- All Japanese/Chinese term fields, definitions and glossary data match the previous release; SQLite integrity check passed, with no dangling definition references.
- 768 independent Yomitan IndexedDB comparisons passed with zero mismatches, using a new fixture selected directly from the original dictionary ZIPs.
- Application tests: 86 passed, 3 Windows-specific checks skipped. Launcher tests: 21 passed.
- Real dictionary preview/full-result tests verify English definitions and Korean conjugations through Python, the Node worker and SQLite.
- The native Windows host retains its UTF-8 stream, App ID, taskbar icon and error-reporting fixes.
- Native Windows GUI/OCR/DeepL execution was not available in this Linux environment.
