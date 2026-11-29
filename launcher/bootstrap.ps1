# Windows PowerShell 5.1. This runs only before a successful setup marker exists.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'Continue'
$root = $env:POINT_TRANSLATE_INSTALL_ROOT
$sourceExe = $env:POINT_TRANSLATE_SOURCE_EXE
$expectedHash = $env:POINT_TRANSLATE_PAYLOAD_SHA256
$expectedLength = [long]$env:POINT_TRANSLATE_PAYLOAD_LENGTH
$app = Join-Path $root 'app'
$transcriptStarted = $false
$archivePath = Join-Path $root 'payload.installing.zip'
$stage = Join-Path $root ('extracting-' + $PID)

function Write-AtomicText([string]$Path, [string]$Text, [System.Text.Encoding]$Encoding) {
    $temp = $Path + '.new'
    [System.IO.File]::WriteAllText($temp, $Text, $Encoding)
    Move-Item -LiteralPath $temp -Destination $Path -Force
}

function Test-PayloadReady {
    $readyFile = Join-Path $root 'payload-ready.txt'
    if (-not (Test-Path -LiteralPath $readyFile -PathType Leaf)) { return $false }
    if ([System.IO.File]::ReadAllText($readyFile).Trim() -ne $expectedHash) { return $false }
    foreach ($relative in @(
        'point_and_translate.py', 'desktop_launcher.py', 'app_paths.py',
        'cjk_words.py', 'dictionary_bridge.py', 'dictionary_worker.mjs',
        'dictionary_database.mjs', 'dictionary_importer.py', 'dictionary_viewer.py',
        'japanese_reading.py', 'ui_i18n.py', 'clipboard_support.py', 'process_pause.py',
        'locales\en.json', 'data\japanese-romaji.json', 'data\dictionary-manifest.json',
        'split_assets.py', 'bundled_data.py', 'vendor\dictionary_engine\js\language\translator.js'
    )) {
        if (-not (Test-Path -LiteralPath (Join-Path $app $relative) -PathType Leaf)) { return $false }
    }
    $splitPath = Join-Path $app 'split-assets.json'
    if (Test-Path -LiteralPath $splitPath -PathType Leaf) {
        try {
            $split = Get-Content -LiteralPath $splitPath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($split.format -ne 1) { return $false }
            foreach ($asset in $split.assets.PSObject.Properties) {
                foreach ($part in $asset.Value.parts) {
                    $partPath = Join-Path $app $part.path
                    if (-not (Test-Path -LiteralPath $partPath -PathType Leaf)) { return $false }
                    if ((Get-Item -LiteralPath $partPath).Length -ne $part.bytes) { return $false }
                }
            }
        } catch { return $false }
    } else {
        foreach ($relative in @('data\cjk.sqlite3', 'runtime\node.exe')) {
            if (-not (Test-Path -LiteralPath (Join-Path $app $relative) -PathType Leaf)) { return $false }
        }
    }
    return $true
}

function Expand-OriginalPayload {
    if (Test-PayloadReady) {
        Write-Host '[OK] Original application files are already extracted.'
        return
    }
    Write-Host '[EXTRACT] Preparing the original application and offline dictionaries...'
    $inputStream = $null
    $outputStream = $null
    try {
        $inputStream = [System.IO.File]::Open($sourceExe, 'Open', 'Read', 'Read')
        if ($inputStream.Length -lt 64) { throw 'The executable is incomplete. Download it again.' }
        [void]$inputStream.Seek(-64, [System.IO.SeekOrigin]::End)
        $footer = New-Object byte[] 64
        if ($inputStream.Read($footer, 0, 64) -ne 64) { throw 'Cannot read the application payload.' }
        $magic = [System.Text.Encoding]::ASCII.GetString($footer, 0, 15)
        $offset = [long][System.BitConverter]::ToUInt64($footer, 16)
        $length = [long][System.BitConverter]::ToUInt64($footer, 24)
        $footerHash = ([System.BitConverter]::ToString($footer, 32, 32)).Replace('-', '').ToLowerInvariant()
        if ($magic -ne 'POINTTRANSLATE1' -or $offset -lt 1024 -or
            $length -ne $expectedLength -or $footerHash -ne $expectedHash -or
            $offset + $length + 64 -ne $inputStream.Length) {
            throw 'The executable payload is incomplete or invalid. Download it again.'
        }
        [void]$inputStream.Seek($offset, [System.IO.SeekOrigin]::Begin)
        $outputStream = [System.IO.File]::Create($archivePath)
        $buffer = New-Object byte[] (1024 * 1024)
        $remaining = $length
        while ($remaining -gt 0) {
            $wanted = [int][System.Math]::Min([long]$buffer.Length, $remaining)
            $count = $inputStream.Read($buffer, 0, $wanted)
            if ($count -le 0) { throw 'The application download is truncated.' }
            $outputStream.Write($buffer, 0, $count)
            $remaining -= $count
            Write-Progress -Activity 'Point & Translate - first run' -Status 'Preparing bundled files' -PercentComplete ([int](100 * ($length - $remaining) / $length))
        }
    } finally {
        if ($null -ne $outputStream) { $outputStream.Dispose() }
        if ($null -ne $inputStream) { $inputStream.Dispose() }
        Write-Progress -Activity 'Point & Translate - first run' -Completed
    }
    Write-Host '[VERIFY] Checking the original ZIP checksum...'
    $actualHash = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualHash -ne $expectedHash) { throw 'The ZIP checksum does not match. Download the EXE again.' }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($archivePath, $stage)
    $extracted = Join-Path $stage 'Point-Translate-main'
    if (-not (Test-Path -LiteralPath (Join-Path $extracted 'point_and_translate.py'))) {
        throw 'The original application entry point is missing.'
    }
    if (Test-Path -LiteralPath $app) {
        # Restore original files on repair, keeping user-created configuration/dictionaries.
        foreach ($file in Get-ChildItem -LiteralPath $extracted -Recurse -File) {
            $relative = $file.FullName.Substring($extracted.Length + 1)
            $destination = Join-Path $app $relative
            [void][System.IO.Directory]::CreateDirectory([System.IO.Path]::GetDirectoryName($destination))
            [System.IO.File]::Copy($file.FullName, $destination, $true)
        }
    } else {
        [System.IO.Directory]::Move($extracted, $app)
    }
    Write-AtomicText (Join-Path $root 'payload-ready.txt') $expectedHash (New-Object System.Text.UTF8Encoding $false)
    Write-Host '[OK] Original application extracted.'
}

function Invoke-PythonProbe([string]$Program, [string]$Prefix) {
    $probe = "import sys,struct,tkinter; assert sys.version_info[:2]==(3,12) and struct.calcsize('P')==8; print(sys.executable)"
    $process = New-Object System.Diagnostics.Process
    try {
        $process.StartInfo.FileName = $Program
        $process.StartInfo.Arguments = $Prefix + ' -c "' + $probe + '"'
        $process.StartInfo.UseShellExecute = $false
        $process.StartInfo.CreateNoWindow = $true
        $process.StartInfo.RedirectStandardOutput = $true
        $process.StartInfo.RedirectStandardError = $true
        $process.StartInfo.StandardOutputEncoding = New-Object System.Text.UTF8Encoding $false
        $process.StartInfo.StandardErrorEncoding = New-Object System.Text.UTF8Encoding $false
        [void]$process.Start()
        # The probe emits a single path or a short exception, so these pipes cannot fill.
        $text = $process.StandardOutput.ReadToEnd().Trim()
        [void]$process.StandardError.ReadToEnd()
        $process.WaitForExit()
        if ($process.ExitCode -eq 0 -and $text -and (Test-Path -LiteralPath $text -PathType Leaf)) { return $text }
    } catch {
        return $null
    } finally {
        $process.Dispose()
    }
    return $null
}

function Find-AppPython {
    $launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($launcher) {
        $found = Invoke-PythonProbe $launcher.Source '-3.12'
        if ($found) { return $found }
    }
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe')
    )
    if ($env:ProgramFiles) { $candidates += Join-Path $env:ProgramFiles 'Python312\python.exe' }
    foreach ($key in @('HKCU:\Software\Python\PythonCore\3.12\InstallPath', 'HKLM:\Software\Python\PythonCore\3.12\InstallPath')) {
        if (Test-Path -LiteralPath $key) {
            $location = (Get-Item -LiteralPath $key).GetValue('')
            if ($location) { $candidates += Join-Path $location 'python.exe' }
        }
    }
    $pathPython = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($pathPython -and $pathPython.Source -notlike '*\Microsoft\WindowsApps\*') { $candidates += $pathPython.Source }
    foreach ($candidate in $candidates | Select-Object -Unique) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) {
            $found = Invoke-PythonProbe $candidate ''
            if ($found) { return $found }
        }
    }
    return $null
}

try {
    if (-not $root -or -not $sourceExe -or $expectedHash -notmatch '^[a-f0-9]{64}$') { throw 'Missing launcher information.' }
    [Console]::Title = 'Point & Translate - First run setup'
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
    $OutputEncoding = [Console]::OutputEncoding
    Start-Transcript -LiteralPath (Join-Path $root 'setup.log') -Append | Out-Null
    $transcriptStarted = $true
    Write-Host 'Point & Translate - first run setup'
    Write-Host 'This check runs once after successful setup. Internet may be needed for missing components.'
    Write-Host ''
    Expand-OriginalPayload
    # The following helper changes only the launch route; the original app stays untouched.
    $entrySource = @'
@@SINGLE_EXE_ENTRY@@
'@
    [System.IO.File]::WriteAllText((Join-Path $app 'single_exe_entry.py'), $entrySource, (New-Object System.Text.UTF8Encoding $false))
    $python = Find-AppPython
    if (-not $python) {
        $winget = Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $winget) {
            throw 'Python 3.12 x64 with Tcl/Tk is missing, and WinGet is unavailable. Install Python 3.12 from python.org (include Tcl/Tk), then open this EXE again.'
        }
        Write-Host '[INSTALL] Python 3.12 x64...'
        & $winget.Source install --id Python.Python.3.12 --exact --source winget --architecture x64 --scope user --silent --accept-package-agreements --accept-source-agreements
        $python = Find-AppPython
        if (-not $python) { throw 'Python 3.12 x64 is still unavailable. Check the installer output, then open this EXE again.' }
    }
    Write-Host ('[OK] Python: ' + $python)
    Set-Location -LiteralPath $app
    Write-Host '[CHECK] Running the original dependency/OCR/Chrome/dictionary setup...'
    & $python '-u' (Join-Path $app 'point_and_translate.py') '--setup'
    $setupExit = $LASTEXITCODE
    if ($setupExit -ne 0) { throw ('The original application setup returned exit code ' + $setupExit + '. Resolve the message above, then open this EXE again.') }
    # Publish the interpreter path before the ready marker. Interrupted setup remains retryable.
    Write-AtomicText (Join-Path $root 'python-path.txt') $python ([System.Text.Encoding]::Unicode)
    $state = @{ payload_sha256 = $expectedHash; python = $python; completed_at = [DateTime]::UtcNow.ToString('o'); setup_exit_code = 0 } | ConvertTo-Json
    Write-AtomicText (Join-Path $root 'setup-complete.json') $state (New-Object System.Text.UTF8Encoding $false)
    Write-Host ''
    Write-Host '[READY] Setup completed. Starting Point & Translate automatically...'
    if ($transcriptStarted) { Stop-Transcript | Out-Null; $transcriptStarted = $false }
    exit 0
} catch {
    Write-Host ''
    Write-Host ('[ERROR] ' + $_.Exception.Message) -ForegroundColor Red
    Write-Host ('Setup log: ' + (Join-Path $root 'setup.log'))
    if ($transcriptStarted) { Stop-Transcript | Out-Null; $transcriptStarted = $false }
    [void](Read-Host 'Press Enter to close; open the EXE again after fixing the problem')
    exit 1
} finally {
    if (Test-Path -LiteralPath $archivePath) { Remove-Item -LiteralPath $archivePath -Force -ErrorAction SilentlyContinue }
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue }
}
