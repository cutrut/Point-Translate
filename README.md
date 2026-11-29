# Point & Translate

Look up words on screen and translate selections with DeepL. Includes **Jitendex** (Japanese–English), **KRDICT EN** (Korean–English) and **CC-CEDICT** (Chinese–English). Import compatible dictionary ZIPs in **Reading**.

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
