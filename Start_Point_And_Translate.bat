@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Point ^& Translate Launcher
set "PYTHONUTF8=1"

pushd "%~dp0" || goto folder_error
set "HD_APP=point_and_translate.py"

if not exist "%HD_APP%" (
    echo [ERROR] Cannot find %HD_APP%.
    echo Keep the BAT and Python file in the same folder, then try again.
    goto failed
)

for %%F in (cjk_words.py japanese_reading.py ui_i18n.py clipboard_support.py dictionary_importer.py dictionary_viewer.py locales\en.json dictionary_bridge.py dictionary_worker.mjs dictionary_database.mjs process_pause.py data\japanese-romaji.json vendor\dictionary_engine\js\language\translator.js split_assets.py app_paths.py bundled_data.py data\dictionary-manifest.json) do if not exist "%%F" (
    echo [ERROR] Missing %%F. Extract the complete ZIP including data/.
    goto failed
)
call :find_python
if not defined HD_PY (
    echo [ERROR] Cannot find Python 3.12 x64 with Tkinter.
    echo Run Check_And_Install.bat first.
    goto failed
)

echo Preparing bundled files...
"%HD_PY%" "split_assets.py" --prepare
if errorlevel 1 goto failed

if /i "%~1"=="settings" goto settings

rem Only start Chrome for the app's default local DeepL Web configuration.
findstr /b /r /c:"TRANSLATE_BACKEND[ ]*=[ ]*.deepl_web." "%HD_APP%" >nul
if errorlevel 1 goto run
findstr /b /c:"DEEPL_WEB_CDP_URL" "%HD_APP%" | findstr /l /c:"http://127.0.0.1:9222" >nul
if errorlevel 1 goto run

call :cdp_ready
if not errorlevel 1 goto run

set "HD_CHROME="
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "HD_CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not defined HD_CHROME if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set "HD_CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not defined HD_CHROME if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" set "HD_CHROME=%LocalAppData%\Google\Chrome\Application\chrome.exe"
if not defined HD_CHROME for /f "delims=" %%G in ('where chrome.exe 2^>nul') do if not defined HD_CHROME set "HD_CHROME=%%G"
if not defined HD_CHROME (
    echo [WARNING] Chrome was not found. Starting Point ^& Translate anyway.
    goto run
)

rem Keep Chrome's growing profile outside split-source distributions as well.
set "HD_BROWSER_PROFILE=%CD%\BotChromeProfile"
if exist "split-assets.json" (
    set "HD_BROWSER_PROFILE=%USERPROFILE%\AppData\Local\PointTranslate\app\BotChromeProfile"
    if defined LOCALAPPDATA set "HD_BROWSER_PROFILE=%LOCALAPPDATA%\PointTranslate\app\BotChromeProfile"
)
echo Opening the dedicated DeepL Chrome window...
start "" "%HD_CHROME%" --remote-debugging-port=9222 --user-data-dir="%HD_BROWSER_PROFILE%" "https://www.deepl.com/en/translator"
for /l %%I in (1,1,12) do (
    call :cdp_ready
    if not errorlevel 1 goto run
    timeout /t 1 /nobreak >nul
)
echo [WARNING] Chrome is not ready on port 9222. Starting Point ^& Translate anyway.

:run
"%HD_PY%" "%HD_APP%"
set "HD_EXIT=%errorlevel%"
goto finished

:settings
"%HD_PY%" "%HD_APP%" --settings
set "HD_EXIT=%errorlevel%"

:finished
popd
echo.
echo Point ^& Translate has exited. Check the messages above for errors.
pause
exit /b %HD_EXIT%

:failed
popd
pause
exit /b 1

:folder_error
echo [ERROR] Cannot open the launcher folder.
pause
exit /b 1

:cdp_ready
"%HD_PY%" -c "import http.client,json,sys; c=http.client.HTTPConnection('127.0.0.1',9222,timeout=0.6); c.request('GET','/json/version'); r=c.getresponse(); sys.exit(0 if r.status==200 and json.load(r).get('webSocketDebuggerUrl') else 1)" >nul 2>&1
exit /b %errorlevel%

:find_python
set "HD_PY="
for /f "delims=" %%P in ('py -3.12 -c "import sys,struct,tkinter; assert sys.version_info[:2]==(3,12) and struct.calcsize('P')==8; print(sys.executable)" 2^>nul') do set "HD_PY=%%P"
if defined HD_PY exit /b 0
for %%P in ("%LocalAppData%\Programs\Python\Python312\python.exe" "%ProgramFiles%\Python312\python.exe") do if not defined HD_PY if exist "%%~P" (
    "%%~P" -c "import sys,struct,tkinter; sys.exit(0 if sys.version_info[:2]==(3,12) and struct.calcsize('P')==8 else 1)" >nul 2>&1
    if not errorlevel 1 set "HD_PY=%%~P"
)
if not defined HD_PY exit /b 1
exit /b 0
