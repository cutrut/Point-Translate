# Point & Translate

Look up words on screen and translate selections with DeepL. Includes **Jitendex** (Japanese–English), **KRDICT EN** (Korean–English) and **CC-CEDICT** (Chinese–English). Import compatible dictionary ZIPs in **Reading**.

## Source package: every file below 25 MB

Every file in the extracted source folder is below **25,000,000 bytes**. The
dictionary is stored in 15 parts and Windows Node in 4 parts, each at most
**24,000,000 bytes**. Keep every `.partNNN` file and `split-assets.json`.

Run `Check_And_Install.bat`, then `Start_Point_And_Translate.bat` as before.
No manual joining is required. The app verifies SHA-256 and reconstructs the
identical original files outside the source folder, without network access.
On Windows, app data goes in `%LOCALAPPDATA%\PointTranslate\app`; restored Node
goes in `%LOCALAPPDATA%\PointTranslate\cache\bundled-assets`. These runtime
copies can exceed 25 MB; the source folder stays below the limit. Source setup
still requires Python 3.12 x64 and the packages in `requirements.txt`.

Verify parts and file sizes with `py -3.12 split_assets.py --check`, or prepare
runtime data with `py -3.12 split_assets.py --prepare`. After replacing large
source assets, run `py -3.12 tools/split_large_files.py` to split them again.

## Windows

- Open **Point-Translate.exe**. The first launch of a new build checks/installs missing components in CMD; internet may be required. Later launches open the app directly.
- Requires Windows x64 and compatible Snipping Tool/OneOCR. Without WinGet, install Python 3.12 x64 with Tcl/Tk, then reopen the EXE.
- DeepL translation needs **Chrome and internet**. Keep the Chrome window opened by the app and select the translation languages on DeepL.
- Minimise the app while reading/playing. Pin **Point & Translate** from its window or Start menu.

## Default keys

| Key | Action |
| --- | --- |
| `2` | Look up/translate the word at the pointer |
| Hold `1`, sweep, release | Translate the selected text |
| `Ctrl+C` | Copy the highlighted word |
| Hold `3`, sweep, release | Copy selected words |
| `F7` | Refresh screen OCR |
| `F8` | Toggle virtual pointer |
| `F9` | Pause/resume the foreground application |
| `Esc` | Exit |

Change keys in the app and **Save**. Virtual-pointer movement defaults to `Alt` + arrow keys.

## Source and troubleshooting

- Windows source: install Python 3.12 x64, run `Check_And_Install.bat`, then `Start_Point_And_Translate.bat`.
- `Point-Translate.exe --settings` opens settings only; `--repair` repeats component checks.
- EXE logs: `%LOCALAPPDATA%\PointTranslate\SingleExe\<build>\startup.log` and `setup.log`.
- Linux/macOS: [PORTABLE.md](PORTABLE.md). Licences and attribution: [THIRD_PARTY.md](THIRD_PARTY.md).
- Vietnamese guide: [README.vi.md](README.vi.md).
