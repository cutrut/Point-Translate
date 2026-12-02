



https://github.com/user-attachments/assets/d77d51e8-5d3d-48fe-a148-32d11bb9f9b4





# Point & Translate
<img width="1774" height="887" alt="Point-Translate-banner" src="https://github.com/user-attachments/assets/3ccec9da-7bbe-4d43-a79d-d07367892074" />

Guide for **version 5.11.3**. Read text on screen with OCR, highlight the word at the pointer, and press a key to look it up. Sweep over words to translate a selection with DeepL or copy the text.

- Offline Japanese, Korean and Chinese dictionaries are included in the full source and Windows EXE.
- Online word/selection translation uses DeepL in a dedicated Chrome window.
- Includes a virtual pointer, editable hotkeys, dictionary ZIP imports and foreground-process pause/resume.

Vietnamese guide: [README.vi.md](README.vi.md).

## 1. Start on Windows

1. Open `Point-Translate.exe`.
2. On the first launch of a new build, let CMD check/install missing components. Downloads require internet. The app starts after successful setup; later launches skip that setup console.
3. In the Chrome window opened by the app, complete any DeepL verification and select the source/target languages. Keep that window open.
4. Minimise **Point & Translate**, return to your reading app or game, point at text and press **`2`**.
5. Hold **`1`**, sweep over words and release to translate a selection. Use **`Ctrl+C`** on the highlighted word or hold **`3`** to collect words for copying only.

Pin **Point & Translate** from its running window or Start-menu shortcut. The EXE is the entry point; you do not need to open Python/BAT files manually in EXE mode.

### Requirements

| Component | Requirement |
| --- | --- |
| OS | Windows x64 with compatible Snipping Tool/OneOCR; this EXE is not a macOS/Linux executable |
| Python | **Python 3.12 x64 with Tcl/Tk**; setup finds an existing installation or attempts installation through WinGet |
| OCR | A matching OneOCR engine set; setup looks in Snipping Tool and attempts to install/update it if needed |
| DeepL | Google Chrome and internet |
| Storage | Space for the EXE, extracted data and dependencies; about **2 GB free** is recommended |

The single EXE extracts its files under `%LOCALAPPDATA%\PointTranslate\SingleExe\`. Python/dependencies may be installed on the computer during setup. Without WinGet, install Python 3.12 x64 with Tcl/Tk and Chrome manually, then reopen the EXE. Compatibility depends on the Windows build, OCR engine and target application.

## 2. Default keys

| Key | Action |
| --- | --- |
| `2` | Capture fresh pixels and look up/translate the word at the pointer |
| Hold `1`, sweep, release | Translate collected text |
| `Ctrl+C` | Copy the highlighted word; ordinary copy passes through when no highlighted word is available |
| Hold `3`, sweep, release | Copy collected words without requesting translation |
| `F7` | Refresh OCR without translating |
| `F8` | Toggle the virtual pointer |
| Hold left `Alt` + arrow keys | Move the virtual pointer with the keyboard |
| `F9` | Pause/resume the foreground application |
| `Esc` | Exit |

In **Actions** or **Pointer**, click an action's key button, press and release the new key, then click **Save**. Duplicate bindings are rejected. Minimise the settings window or return to your game to use hotkeys.

Hovering highlights text; the lookup key requests translation. A word popup closes when the pointer leaves its word or the text changes/moves. Selection popups close after moving roughly 120 px or starting another lookup.

## 3. Dictionaries and languages

### Included in 5.11.3

| Dictionary | Meanings | Purpose |
| --- | --- | --- |
| **Jitendex** | Japanese → English | Japanese words and inflected forms |
| **KRDICT EN** | Korean → English | Korean words; for example, `학교` includes `school` |
| **CC-CEDICT** | Chinese → English | Simplified and traditional Chinese |

**STDICT and KRDICT VI are excluded from the bundled data.** Included dictionary meanings are English. Changing the interface language does not translate dictionary entries into another language. Local definitions appear first; a fresh DeepL result is added when available. Offline lookup needs no network; text requested for online translation is sent through DeepL.

The Yomitan engine handles Japanese/Korean/Chinese dictionary matching and inflections, such as `먹었습니다` → `먹다`. Results depend on OCR accuracy and dictionary coverage. Japanese lookup also includes reading/romaji display support.

### Three independent language settings

| Setting | Controls |
| --- | --- |
| **Interface language** | Buttons, labels and messages; includes Vietnamese |
| **Reading** | Word recognition: Auto, Japanese, Korean or Chinese |
| **DeepL** in Chrome | Source and target languages for online translation |

**Auto** detects kana and Hangul. Select Japanese/Chinese explicitly for ambiguous Han-only text. Other languages mainly use OCR word boxes/spaces; Vietnamese compounds such as “học sinh” can be split into separate syllables.

### Full meanings and dictionary imports

1. Open **Reading → Dictionaries — search / add ZIPs**. Labels follow the selected interface language.
2. Use **Search / all meanings** to enter a word, choose `ja`, `ko` or `zh`, and view full definitions. The on-screen popup shows a bounded preview.
3. In **Installed dictionaries**, select the new dictionary's language.
4. Optionally enable **Prioritise new dictionary** before importing.
5. Click **Add dictionary ZIP…**, select a compatible **Yomitan/Yomichan v3 ZIP** without extracting it, and wait for completion.

Duplicate dictionary titles are rejected. Added dictionaries are stored separately in `data\custom.sqlite3`; restart if the app requests it. Frequency/metadata-only ZIPs supplement existing words rather than supplying new definitions. Dictionary images/media are not fully rendered by the text display.

## 4. DeepL, virtual pointer and process pause

### DeepL

- Keep the dedicated Chrome window opened by the app. A DeepL tab in an ordinary Chrome window may belong to a different session.
- Choose translation languages on DeepL itself. Reading/interface language settings do not change DeepL's target language.
- Complete verification manually if requested. Each lookup requests fresh output; stale output is not reused as a new translation.
- If OCR/dictionaries are ready but DeepL is unavailable, local meanings can still appear. Selection translation requires a working DeepL session.

### Virtual pointer (`F8`)

Use it for games/VNs that hide or lock the cursor. Windows can use raw mouse movement to move the virtual pointer. Configured movement keys are also available, defaulting to **left Alt + arrows**. Press `F8` again to disable it.

### Pause/resume (`F9`)

Bring the target application forward and press `F9`; press again to resume the same process, including after switching windows. **Pause app** shows its status and offers a button for the most recent external application. Point & Translate continues running while that process is paused.

This suspends the process rather than activating the game's Pause command. It depends on access permissions and the application; failures are reported. Normal app exit requests resuming a paused process.

## 5. Settings, data and logs

For the current Windows EXE, press **Win+R** and open `%LOCALAPPDATA%\PointTranslate\SingleExe\`. Each `<build>` directory represents one packaged build.

| Path under `<build>` | Contents |
| --- | --- |
| `setup.log` | First-run dependency/setup output |
| `launcher.log` | Native EXE startup steps |
| `startup.log` | Application log and tracebacks |
| `app\keybindings.json` | Saved hotkeys |
| `app\word_settings.json` | Reading language |
| `app\ui_settings.json` | Interface language |
| `app\data\custom.sqlite3` | Imported dictionaries |
| `app\BotChromeProfile\` | Dedicated DeepL browser profile |

Shared OCR engine files are in `%USERPROFILE%\.config\oneocr\`. Direct Windows source runs keep configuration/data/profile in the source directory.

**Back up before switching builds:** exit the app and save your configuration files and custom dictionary. Keep any remaining `custom.sqlite3-wal`/`custom.sqlite3-shm` with `custom.sqlite3`. EXE state is stored per build; opening a new EXE does not automatically migrate custom dictionaries/settings.

Open PowerShell beside the EXE for these commands:

```powershell
.\Point-Translate.exe --settings
.\Point-Translate.exe --repair
```

`--settings` opens controls without starting OCR; an unprepared EXE still needs initial setup. `--repair` repeats dependency checks/setup after missing or interrupted components; it is not a user-data deletion command.

## 6. Troubleshooting

| Symptom | Check |
| --- | --- |
| No app after opening the EXE | Allow first-run setup to finish; inspect `launcher.log`, `setup.log`, `startup.log` in the latest build directory. Resolve the reported dependency, reopen or use `--repair` |
| Python/WinGet missing | Install **Python 3.12 x64 with Tcl/Tk** manually; another Python version or 32-bit installation does not satisfy this requirement |
| OneOCR cannot load | Install/update Snipping Tool, run `--repair`, and inspect the actual error. The engine needs a matching set of `oneocr.dll`, `oneocr.onemodel`, `onnxruntime.dll` |
| Highlight/local meaning works, translation does not | Check internet, verification, DeepL languages and the dedicated Chrome session; restart the app if that browser session was closed |
| Hotkeys do nothing | Minimise settings, focus the game, save bindings, and choose keys that do not conflict with game actions |
| Missing/incorrect OCR words | Try larger/clearer text, press `F7`, and select the Reading language for ambiguous Japanese/Chinese text |
| Game capture/overlay fails or cursor is locked | Try windowed/Borderless mode and `F8`; capture, overlays and global keys depend on the game |
| Dictionary ZIP rejected | Check Yomitan/Yomichan v3 format, language, archive integrity and whether its title is already installed |

**HOI4 is a known incompatibility.** Small/stylised text, moving backgrounds and content that blocks screen capture can reduce OCR/overlay reliability. Support in one game does not establish support in another.

## 7. Run from source

For the full **Point-Translate-Source.zip** on Windows, extract the entire tree and retain `data/`, `runtime/`, `locales/`, `vendor/`. Install Python 3.12 x64 with Tcl/Tk, then run:

```bat
Check_And_Install.bat
Start_Point_And_Translate.bat
```

For settings only:

```bat
Start_Point_And_Translate.bat settings
```

**Point-Translate-Portable-Source.zip** omits the database and native Node executables. Build/download the data and prepare a suitable runtime before running this smaller source package. Pinned dictionary sources and database rebuild instructions are in [THIRD_PARTY.md](THIRD_PARTY.md) and `tools/`. The full source ZIP includes the Windows host builder in `launcher/`.

## 8. macOS / Linux and validation scope

| Native package | Opening and requirements |
| --- | --- |
| macOS | arm64 for Apple Silicon or x86_64 for Intel; **macOS 13+**. Extract, move `.app` to Applications, allow Screen Recording and Accessibility/Input Monitoring, then restart. Existing packages are ad-hoc signed and not notarised |
| Linux | x86_64, **X11/Xorg**, glibc **2.38+**. Extract tar.gz and run `Point-Translate`, preserving its executable bit. Wayland/ARM packages are not included |

Native Mac/Linux packages include Python/Node and use Apple Vision on Mac or Tesseract on Linux. DeepL requires Chrome/Chromium and internet. Keep the Linux executable in a permanent location so its application-menu shortcut remains valid.

**Previously released Mac/Linux native packages have not been rebuilt with the 5.11.3 dictionaries.** The dictionary table above applies to current source and Windows EXE 5.11.3. See [PORTABLE.md](PORTABLE.md) for platform logs, build details and usage.

The 5.11.3 dictionary engine passed 768 comparisons against Yomitan with zero mismatches. Native Windows GUI execution was not performed in this test environment. The earlier Linux package was exercised on a virtual X11 desktop; macOS execution has not been tested on macOS. These checks do not verify every game or the complete DeepL translation workflow.

Source/licences: [LICENSE](LICENSE), [THIRD_PARTY.md](THIRD_PARTY.md). Linked documents are included in the source package.
