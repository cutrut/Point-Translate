#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#include <windows.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shobjidl.h>
#include <propidl.h>
#include <strsafe.h>
#include <stdio.h>
#include <io.h>
#include <stdlib.h>
#include "resources.h"

#define CAP 32768
#define APP_ID_W L"PointTranslate.Desktop"
static WCHAR source_exe[CAP], install_root[CAP], app_dir[CAP];
static WCHAR setup_script[CAP], ready_path[CAP], python_record[CAP], log_path[CAP];
static WCHAR python_path[CAP], command[CAP], system_dir[CAP];
static WCHAR installed_exe[CAP], python_home[CAP];
static WCHAR native_log[CAP];
static int supervised_child;

static void launcher_note(const WCHAR *message) {
    DWORD saved = GetLastError();
    if (native_log[0]) {
        WCHAR line[2048];
        char encoded[8192];
        SYSTEMTIME now;
        GetSystemTime(&now);
        StringCchPrintfW(line, 2048, L"%04u-%02u-%02u %02u:%02u:%02u pid=%lu %s\r\n",
            now.wYear, now.wMonth, now.wDay, now.wHour, now.wMinute, now.wSecond,
            GetCurrentProcessId(), message);
        int length = WideCharToMultiByte(CP_UTF8, 0, line, -1, encoded, sizeof(encoded), NULL, NULL);
        HANDLE file = CreateFileW(native_log, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
        if (file != INVALID_HANDLE_VALUE) {
            DWORD written;
            if (length > 1) WriteFile(file, encoded, (DWORD)length - 1, &written, NULL);
            CloseHandle(file);
        }
    }
    SetLastError(saved);
}

static void read_log_tail(const WCHAR *path, WCHAR *output, size_t capacity) {
    output[0] = 0;
    if (!path[0]) return;
    HANDLE file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) return;
    LARGE_INTEGER size, position;
    char bytes[3000];
    DWORD count = 0;
    if (GetFileSizeEx(file, &size)) {
        position.QuadPart = size.QuadPart > (LONGLONG)sizeof(bytes) ? size.QuadPart - sizeof(bytes) : 0;
        SetFilePointerEx(file, position, NULL, FILE_BEGIN);
        ReadFile(file, bytes, sizeof(bytes), &count, NULL);
    }
    CloseHandle(file);
    if (count) {
        int length = MultiByteToWideChar(CP_UTF8, 0, bytes, (int)count, output, (int)capacity - 1);
        if (length > 0) output[length] = 0;
    }
}

static BOOL set_runtime_environment(const WCHAR *name, const WCHAR *value) {
    // CPython reads the CRT's _wenviron snapshot. Updating only the Windows
    // environment block leaves CPython's encoding and identity flags stale.
    int crt_error = _wputenv_s(name, value ? value : L"");
    BOOL os_updated = SetEnvironmentVariableW(name, value);
    if (crt_error || !os_updated) launcher_note(L"Cannot synchronize a runtime environment variable.");
    return crt_error == 0 && os_updated;
}

static int exists_file(const WCHAR *path) {
    DWORD attributes = GetFileAttributesW(path);
    return attributes != INVALID_FILE_ATTRIBUTES && !(attributes & FILE_ATTRIBUTE_DIRECTORY);
}

static int directory(const WCHAR *path) {
    if (CreateDirectoryW(path, NULL)) return 1;
    return GetLastError() == ERROR_ALREADY_EXISTS &&
        (GetFileAttributesW(path) & FILE_ATTRIBUTE_DIRECTORY);
}

static void error_message(const WCHAR *message, const WCHAR *details) {
    launcher_note(message);
    if (details) launcher_note(details);
    if (supervised_child) return; // The launcher owns one error dialog, even after a native crash.
    WCHAR *text = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, CAP * sizeof(WCHAR));
    if (!text) { MessageBoxW(NULL, message, L"Point & Translate", MB_OK | MB_ICONERROR); return; }
    WCHAR *app_tail = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, 4000 * sizeof(WCHAR));
    WCHAR *host_tail = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, 4000 * sizeof(WCHAR));
    if (app_tail) read_log_tail(log_path, app_tail, 4000);
    if (host_tail) read_log_tail(native_log, host_tail, 4000);
    StringCchPrintfW(text, CAP, L"%s\n\n%s\n\nStartup log:\n%s\n\nLauncher log:\n%s\n\nPress Ctrl+C to copy this report.",
        message, details ? details : L"", app_tail && app_tail[0] ? app_tail : L"(not written)",
        host_tail && host_tail[0] ? host_tail : L"(not written)");
    MessageBoxW(NULL, text, L"Point & Translate - Startup error", MB_OK | MB_ICONERROR | MB_SETFOREGROUND | MB_TOPMOST);
    if (app_tail) HeapFree(GetProcessHeap(), 0, app_tail);
    if (host_tail) HeapFree(GetProcessHeap(), 0, host_tail);
    HeapFree(GetProcessHeap(), 0, text);
}

static int write_bytes(const WCHAR *path, const unsigned char *bytes, DWORD length) {
    HANDLE file = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) return 0;
    DWORD written = 0;
    BOOL ok = WriteFile(file, bytes, length, &written, NULL);
    CloseHandle(file);
    return ok && written == length;
}

static int read_python_path(void) {
    HANDLE file = CreateFileW(python_record, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) return 0;
    DWORD bytes = 0;
    BOOL ok = ReadFile(file, python_path, sizeof(python_path) - sizeof(WCHAR), &bytes, NULL);
    CloseHandle(file);
    if (!ok || bytes < 4 || bytes % 2) return 0;
    python_path[bytes / 2] = 0;
    if (python_path[0] == 0xfeff) {
        for (DWORD i = 0; i < bytes / 2; ++i) python_path[i] = python_path[i + 1];
    }
    size_t length = 0;
    StringCchLengthW(python_path, CAP, &length);
    while (length && (python_path[length - 1] == L'\r' || python_path[length - 1] == L'\n')) python_path[--length] = 0;
    return length > 0 && exists_file(python_path);
}

static DWORD wait_process(PROCESS_INFORMATION *process) {
    WaitForSingleObject(process->hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(process->hProcess, &code);
    CloseHandle(process->hThread);
    CloseHandle(process->hProcess);
    return code;
}

static DWORD setup(void) {
    if (!write_bytes(setup_script, bootstrap_ps1, sizeof(bootstrap_ps1))) {
        error_message(L"Cannot write the first-run setup script.", install_root);
        return 1;
    }
    WCHAR powershell[CAP], cmd_exe[CAP];
    StringCchPrintfW(powershell, CAP, L"%s\\WindowsPowerShell\\v1.0\\powershell.exe", system_dir);
    StringCchPrintfW(cmd_exe, CAP, L"%s\\cmd.exe", system_dir);
    if (!exists_file(powershell)) {
        error_message(L"Windows PowerShell 5.1 is needed for the first-run setup.", powershell);
        return 1;
    }
    set_runtime_environment(L"POINT_TRANSLATE_INSTALL_ROOT", install_root);
    set_runtime_environment(L"POINT_TRANSLATE_SOURCE_EXE", source_exe);
    set_runtime_environment(L"POINT_TRANSLATE_PAYLOAD_SHA256", PAYLOAD_SHA256_W);
    set_runtime_environment(L"POINT_TRANSLATE_PAYLOAD_LENGTH", PAYLOAD_LENGTH_W);
    set_runtime_environment(L"POINT_TRANSLATE_SETUP_SCRIPT", setup_script);
    set_runtime_environment(L"POINT_TRANSLATE_POWERSHELL", powershell);
    // Environment expansion occurs once. Quoted paths survive spaces, &, Unicode and %.
    StringCchCopyW(command, CAP, L"cmd.exe /d /q /v:off /s /c \"\"%POINT_TRANSLATE_POWERSHELL%\" -NoLogo -NoProfile -ExecutionPolicy Bypass -File \"%POINT_TRANSLATE_SETUP_SCRIPT%\"\"");
    STARTUPINFOW startup = {0};
    PROCESS_INFORMATION process = {0};
    startup.cb = sizeof(startup);
    startup.lpTitle = L"Point & Translate - First run setup";
    if (!CreateProcessW(cmd_exe, command, NULL, NULL, FALSE, CREATE_NEW_CONSOLE, NULL, install_root, &startup, &process)) {
        error_message(L"Cannot open the first-run setup console.", setup_script);
        return 1;
    }
    return wait_process(&process);
}

static BOOL CALLBACK activate_existing(HWND window, LPARAM parameter) {
    if (GetPropW(window, L"PointTranslate.MainWindow")) {
        ShowWindow(window, SW_RESTORE);
        SetForegroundWindow(window);
        *(BOOL *)parameter = TRUE;
        return FALSE;
    }
    return TRUE;
}

static int write_runtime_helpers(void) {
    WCHAR *path = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, CAP * sizeof(WCHAR));
    if (!path) return 0;
    StringCchPrintfW(path, CAP, L"%s\\single_exe_entry.py", app_dir);
    int ok = write_bytes(path, entry_py, sizeof(entry_py));
    StringCchPrintfW(path, CAP, L"%s\\windows_identity.py", app_dir);
    ok = ok && write_bytes(path, identity_py, sizeof(identity_py));
    StringCchPrintfW(path, CAP, L"%s\\point-translate.ico", install_root);
    ok = ok && write_bytes(path, application_ico, sizeof(application_ico));
    HeapFree(GetProcessHeap(), 0, path);
    return ok;
}

static int ensure_installed_copy(void) {
    WCHAR *path = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, CAP * sizeof(WCHAR));
    if (!path) return 0;
    StringCchPrintfW(path, CAP, L"%s\\launcher-build.txt", install_root);
    char previous[sizeof(LAUNCHER_BUILD_A)] = {0};
    DWORD read = 0;
    HANDLE marker = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (marker != INVALID_HANDLE_VALUE) {
        ReadFile(marker, previous, sizeof(previous) - 1, &read, NULL);
        CloseHandle(marker);
    }
    if (exists_file(installed_exe) && !lstrcmpA(previous, LAUNCHER_BUILD_A)) {
        HeapFree(GetProcessHeap(), 0, path);
        return 1;
    }
    WCHAR *temporary = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, CAP * sizeof(WCHAR));
    if (!temporary) { HeapFree(GetProcessHeap(), 0, path); return 0; }
    StringCchPrintfW(temporary, CAP, L"%s\\Point-Translate.installing.exe", install_root);
    int ok = CopyFileW(source_exe, temporary, FALSE) &&
        MoveFileExW(temporary, installed_exe, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH);
    if (ok) ok = write_bytes(path, (const unsigned char *)LAUNCHER_BUILD_A, sizeof(LAUNCHER_BUILD_A) - 1);
    if (!ok) DeleteFileW(temporary);
    HeapFree(GetProcessHeap(), 0, temporary);
    HeapFree(GetProcessHeap(), 0, path);
    return ok;
}

static int start_installed(int settings, int repair, HWND progress) {
    WCHAR event_name[128];
    StringCchPrintfW(event_name, 128, L"Local\\PointTranslate.Ready.%lu.%lu", GetCurrentProcessId(), GetTickCount());
    HANDLE ready = CreateEventW(NULL, TRUE, FALSE, event_name);
    if (!ready) return 0;
    set_runtime_environment(L"POINT_TRANSLATE_SUPERVISED", L"1");
    set_runtime_environment(L"POINT_TRANSLATE_READY_EVENT", event_name);
    StringCchPrintfW(command, CAP, L"\"%s\"%s%s", installed_exe,
        settings ? L" --settings" : L"", repair ? L" --repair" : L"");
    STARTUPINFOW startup = {0};
    PROCESS_INFORMATION process = {0};
    startup.cb = sizeof(startup);
    BOOL created = CreateProcessW(installed_exe, command, NULL, NULL, FALSE, 0, NULL, install_root, &startup, &process);
    DWORD create_error = GetLastError();
    set_runtime_environment(L"POINT_TRANSLATE_SUPERVISED", NULL);
    set_runtime_environment(L"POINT_TRANSLATE_READY_EVENT", NULL);
    if (!created) { CloseHandle(ready); SetLastError(create_error); return 0; }
    launcher_note(L"Installed host started; waiting for a visible window or process exit.");
    CloseHandle(process.hThread);
    HANDLE handles[2] = {process.hProcess, ready};
    DWORD handle_count = 2;
    for (;;) {
        DWORD wait = MsgWaitForMultipleObjects(handle_count, handles, FALSE, INFINITE, QS_ALLINPUT);
        if (wait == WAIT_OBJECT_0) break;
        if (handle_count == 2 && wait == WAIT_OBJECT_0 + 1) {
            launcher_note(L"Application window is visible.");
            if (progress && IsWindow(progress)) DestroyWindow(progress);
            progress = NULL;
            handle_count = 1;
        } else if (wait == WAIT_OBJECT_0 + handle_count) {
            MSG message;
            while (PeekMessageW(&message, NULL, 0, 0, PM_REMOVE)) {
                TranslateMessage(&message);
                DispatchMessageW(&message);
            }
        } else if (wait == WAIT_FAILED) break;
    }
    DWORD code = 1;
    GetExitCodeProcess(process.hProcess, &code);
    BOOL was_visible = WaitForSingleObject(ready, 0) == WAIT_OBJECT_0;
    if (progress && IsWindow(progress)) DestroyWindow(progress);
    CloseHandle(process.hProcess);
    CloseHandle(ready);
    if (code != 0 || !was_visible) {
        WCHAR reason[256];
        StringCchPrintfW(reason, 256, L"The application stopped %s. Exit code: %lu (0x%08lX).",
            was_visible ? L"with an error" : L"before showing its window", code, code);
        error_message(reason, log_path);
    }
    return 1;
}

static HRESULT create_start_menu_shortcut(void) {
    WCHAR *path = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, CAP * sizeof(WCHAR));
    if (!path) return E_OUTOFMEMORY;
    HRESULT result = SHGetFolderPathW(NULL, CSIDL_PROGRAMS | CSIDL_FLAG_CREATE, NULL, SHGFP_TYPE_CURRENT, path);
    if (FAILED(result)) { HeapFree(GetProcessHeap(), 0, path); return result; }
    StringCchCatW(path, CAP, L"\\Point & Translate.lnk");
    IShellLinkW *link = NULL;
    IPropertyStore *properties = NULL;
    IPersistFile *persist = NULL;
    result = CoCreateInstance(&CLSID_ShellLink, NULL, CLSCTX_INPROC_SERVER, &IID_IShellLinkW, (void **)&link);
    if (SUCCEEDED(result)) result = IShellLinkW_SetPath(link, installed_exe);
    if (SUCCEEDED(result)) result = IShellLinkW_SetWorkingDirectory(link, app_dir);
    if (SUCCEEDED(result)) result = IShellLinkW_SetDescription(link, L"Point & Translate");
    if (SUCCEEDED(result)) result = IShellLinkW_SetIconLocation(link, installed_exe, 0);
    if (SUCCEEDED(result)) result = IShellLinkW_QueryInterface(link, &IID_IPropertyStore, (void **)&properties);
    if (SUCCEEDED(result)) {
        const PROPERTYKEY key = {{0x9f4c2855,0x9f79,0x4b39,{0xa8,0xd0,0xe1,0xd4,0x2d,0xe1,0xd5,0xf3}},5};
        PROPVARIANT value = {0};
        value.vt = VT_LPWSTR;
        value.pwszVal = CoTaskMemAlloc(sizeof(APP_ID_W));
        if (!value.pwszVal) result = E_OUTOFMEMORY;
        else {
            CopyMemory(value.pwszVal, APP_ID_W, sizeof(APP_ID_W));
            result = IPropertyStore_SetValue(properties, &key, &value);
            PropVariantClear(&value);
        }
        if (SUCCEEDED(result)) result = IPropertyStore_Commit(properties);
    }
    if (SUCCEEDED(result)) result = IShellLinkW_QueryInterface(link, &IID_IPersistFile, (void **)&persist);
    if (SUCCEEDED(result)) result = IPersistFile_Save(persist, path, TRUE);
    if (persist) IPersistFile_Release(persist);
    if (properties) IPropertyStore_Release(properties);
    if (link) IShellLinkW_Release(link);
    HeapFree(GetProcessHeap(), 0, path);
    return result;
}

/* Python is a library of this GUI process. No python.exe child owns the UI. */
static DWORD start_application(int settings) {
    static WCHAR entry[CAP], library[CAP], dlls[CAP];
    StringCchCopyW(python_home, CAP, python_path);
    WCHAR *separator = NULL;
    for (WCHAR *p = python_home; *p; ++p) if (*p == L'\\' || *p == L'/') separator = p;
    if (!separator) return 1;
    *separator = 0;
    StringCchPrintfW(library, CAP, L"%s\\python312.dll", python_home);
    StringCchPrintfW(dlls, CAP, L"%s\\DLLs", python_home);
    StringCchPrintfW(entry, CAP, L"%s\\single_exe_entry.py", app_dir);
    if (!SetCurrentDirectoryW(app_dir)) return 1;
    launcher_note(L"Opening application logs.");
    if (!_wfreopen(log_path, L"a", stdout) || !_wfreopen(log_path, L"a", stderr) || !_wfreopen(L"NUL", L"r", stdin)) {
        error_message(L"Cannot open the application log.", log_path);
        return 1;
    }
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    SetStdHandle(STD_OUTPUT_HANDLE, (HANDLE)_get_osfhandle(_fileno(stdout)));
    SetStdHandle(STD_ERROR_HANDLE, (HANDLE)_get_osfhandle(_fileno(stderr)));
    SetStdHandle(STD_INPUT_HANDLE, (HANDLE)_get_osfhandle(_fileno(stdin)));
    if (!set_runtime_environment(L"PYTHONUTF8", L"1") ||
        !set_runtime_environment(L"PYTHONIOENCODING", L"utf-8") ||
        !set_runtime_environment(L"POINT_TRANSLATE_APP_EXE", installed_exe) ||
        !set_runtime_environment(L"POINT_TRANSLATE_APP_ROOT", install_root) ||
        !set_runtime_environment(L"POINT_TRANSLATE_PYTHON_EXE", python_path) ||
        !set_runtime_environment(L"POINT_TRANSLATE_EMBEDDED", L"1") ||
        !set_runtime_environment(L"POINT_TRANSLATE_EXIT_CODE", L"pending")) {
        error_message(L"Cannot initialize the application runtime environment.", native_log);
        return 1;
    }
    // Modern Python extension loads use these directories through LoadLibraryEx.
    // Leave the process-wide legacy DLL search policy as it was in source mode.
    AddDllDirectory(python_home);
    AddDllDirectory(dlls);
    launcher_note(L"Loading Python 3.12 runtime library.");
    HMODULE python = LoadLibraryExW(library, NULL, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
    if (!python) {
        fwprintf(stderr, L"Cannot load %s; Windows error %lu\n", library, GetLastError());
        error_message(L"Cannot load the Python runtime library. Run this EXE with --repair.", library);
        return 1;
    }
    typedef void (__cdecl *set_text_function)(const wchar_t *);
    typedef int (__cdecl *main_function)(int, wchar_t **);
    set_text_function set_program = (set_text_function)GetProcAddress(python, "Py_SetProgramName");
    set_text_function set_home = (set_text_function)GetProcAddress(python, "Py_SetPythonHome");
    main_function python_main = (main_function)GetProcAddress(python, "Py_Main");
    if (!set_program || !set_home || !python_main) {
        error_message(L"The Python 3.12 runtime does not export the required embedding APIs.", library);
        return 1;
    }
    // Keep sys.executable pointing at the real interpreter for original guardian workers.
    // The HWND and its actual Windows process belong to Point-Translate.exe.
    set_program(python_path);
    set_home(python_home);
    launcher_note(L"Entering the original application entry script.");
    WCHAR *arguments[] = {python_path, L"-u", entry, L"--settings", NULL};
    int code = python_main(settings ? 4 : 3, arguments);
    if (code == 0) {
        WCHAR status[32] = {0};
        DWORD length = GetEnvironmentVariableW(L"POINT_TRANSLATE_EXIT_CODE", status, 32);
        WCHAR *end = NULL;
        long original = wcstol(status, &end, 10);
        if (!length || length >= 32 || end == status || *end || original < 0 || original > 255) code = 1;
        else code = (int)original;
    }
    if (code != 0) error_message(L"Point & Translate exited with an error. Details are in:", log_path);
    return (DWORD)code;
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR unused, int show) {
    (void)instance; (void)previous; (void)unused; (void)show;
    int argc = 0, settings = 0, repair = 0;
    LPWSTR *argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!argv) return 1;
    for (int i = 1; i < argc; ++i) {
        if (!lstrcmpiW(argv[i], L"--settings") || !lstrcmpiW(argv[i], L"settings")) settings = 1;
        else if (!lstrcmpiW(argv[i], L"--repair")) repair = 1;
        else {
            MessageBoxW(NULL, L"Open the EXE normally to start the app.\n\n--settings: open controls only\n--repair: repeat first-run setup", L"Point & Translate", MB_OK | MB_ICONINFORMATION);
            LocalFree(argv);
            return 1;
        }
    }
    LocalFree(argv);
    DWORD source_length = GetModuleFileNameW(NULL, source_exe, CAP);
    if (!source_length || source_length >= CAP || !GetSystemDirectoryW(system_dir, CAP)) return 1;
    WCHAR *base = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, CAP * sizeof(WCHAR));
    if (!base) return 1;
    DWORD base_length = GetEnvironmentVariableW(L"LOCALAPPDATA", base, CAP);
    if (!base_length || base_length >= CAP) {
        if (FAILED(SHGetFolderPathW(NULL, CSIDL_LOCAL_APPDATA, NULL, SHGFP_TYPE_CURRENT, base))) {
            HeapFree(GetProcessHeap(), 0, base);
            error_message(L"Cannot find your Windows application data folder.", NULL);
            return 1;
        }
        set_runtime_environment(L"LOCALAPPDATA", base);
    }
    StringCchPrintfW(install_root, CAP, L"%s\\PointTranslate", base);
    HeapFree(GetProcessHeap(), 0, base);
    if (!directory(install_root)) goto directory_error;
    StringCchCatW(install_root, CAP, L"\\SingleExe");
    if (!directory(install_root)) goto directory_error;
    StringCchCatW(install_root, CAP, L"\\" INSTALL_ID_W);
    if (!directory(install_root)) goto directory_error;
    StringCchPrintfW(app_dir, CAP, L"%s\\app", install_root);
    StringCchPrintfW(setup_script, CAP, L"%s\\bootstrap.ps1", install_root);
    StringCchPrintfW(ready_path, CAP, L"%s\\setup-complete.json", install_root);
    StringCchPrintfW(python_record, CAP, L"%s\\python-path.txt", install_root);
    StringCchPrintfW(log_path, CAP, L"%s\\startup.log", install_root);
    StringCchPrintfW(installed_exe, CAP, L"%s\\Point-Translate.exe", install_root);
    StringCchPrintfW(native_log, CAP, L"%s\\launcher.log", install_root);
    WCHAR supervisor_flag[8] = {0}, ready_name[128] = {0};
    GetEnvironmentVariableW(L"POINT_TRANSLATE_SUPERVISED", supervisor_flag, 8);
    GetEnvironmentVariableW(L"POINT_TRANSLATE_READY_EVENT", ready_name, 128);
    HANDLE parent_ready = ready_name[0] ? OpenEventW(SYNCHRONIZE, FALSE, ready_name) : NULL;
    supervised_child = !lstrcmpW(supervisor_flag, L"1") && parent_ready != NULL;
    if (parent_ready) CloseHandle(parent_ready);
    launcher_note(supervised_child ? L"Supervised GUI host entered." : L"Launcher entered.");
    if (!lstrcmpW(supervisor_flag, L"1") && ready_name[0] && !supervised_child) {
        error_message(L"Cannot connect to the startup supervisor.", ready_name);
        return 1;
    }

    HANDLE mutex = CreateMutexW(NULL, TRUE, L"Local\\PointTranslate.SingleExe." INSTALL_ID_W);
    if (!mutex) { error_message(L"Cannot create the application startup lock.", NULL); return 1; }
    if (GetLastError() == ERROR_ALREADY_EXISTS) {
        BOOL activated = FALSE;
        EnumWindows(activate_existing, (LPARAM)&activated);
        if (!activated) MessageBoxW(NULL, L"Point & Translate is already running or being set up. Check its existing window.", L"Point & Translate", MB_OK | MB_ICONINFORMATION);
        CloseHandle(mutex);
        return 0;
    }
    // Pinning always targets this persistent copy, independent of the download location.
    if (!supervised_child) {
        HWND progress = CreateWindowExW(WS_EX_TOOLWINDOW, L"STATIC", L"Point & Translate",
            WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_VISIBLE,
            (GetSystemMetrics(SM_CXSCREEN) - 420) / 2, (GetSystemMetrics(SM_CYSCREEN) - 135) / 2,
            420, 135, NULL, NULL, GetModuleHandleW(NULL), NULL);
        if (progress) {
            CreateWindowExW(0, L"STATIC", L"Starting Point & Translate...\r\nPlease wait while the application opens.",
                WS_CHILD | WS_VISIBLE | SS_CENTER, 15, 22, 380, 55,
                progress, NULL, GetModuleHandleW(NULL), NULL);
            UpdateWindow(progress);
        }
        launcher_note(L"Preparing persistent application copy.");
        int installed = !lstrcmpiW(source_exe, installed_exe) || ensure_installed_copy();
        ReleaseMutex(mutex);
        CloseHandle(mutex);
        if (!installed || !start_installed(settings, repair, progress)) {
            if (progress && IsWindow(progress)) DestroyWindow(progress);
            error_message(L"Cannot prepare the installed application.", installed_exe);
            return 1;
        }
        return 0;
    }
    HRESULT identity = SetCurrentProcessExplicitAppUserModelID(APP_ID_W);
    if (FAILED(identity)) {
        error_message(L"Cannot set the application taskbar identity.", NULL);
        CloseHandle(mutex);
        return 1;
    }
    if (repair && exists_file(ready_path) && !DeleteFileW(ready_path)) {
        error_message(L"Cannot reset the setup marker.", ready_path);
        CloseHandle(mutex);
        return 1;
    }
    WCHAR *entry = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, CAP * sizeof(WCHAR));
    if (!entry) { CloseHandle(mutex); return 1; }
    StringCchPrintfW(entry, CAP, L"%s\\single_exe_entry.py", app_dir);
    if (!exists_file(ready_path) || !exists_file(entry)) {
        launcher_note(L"First-run setup is required.");
        if (exists_file(ready_path) && !DeleteFileW(ready_path)) {
            error_message(L"Cannot reset the incomplete setup marker.", ready_path);
            HeapFree(GetProcessHeap(), 0, entry);
            CloseHandle(mutex);
            return 1;
        }
        if (setup() != 0) { HeapFree(GetProcessHeap(), 0, entry); CloseHandle(mutex); return 1; }
    }
    HeapFree(GetProcessHeap(), 0, entry);
    if (!exists_file(ready_path) || !read_python_path()) {
        error_message(L"The saved Python runtime is missing or setup did not complete. Open this EXE with --repair.", install_root);
        CloseHandle(mutex);
        return 1;
    }
    launcher_note(L"Saved setup and Python interpreter found.");
    if (!write_runtime_helpers()) {
        error_message(L"Cannot prepare application identity files.", install_root);
        CloseHandle(mutex);
        return 1;
    }
    // Shortcut COM work ends before OCR starts, preserving the original thread's
    // apartment state for OneOCR/WinRT and other application dependencies.
    HRESULT com = CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    if (SUCCEEDED(com)) {
        HRESULT shortcut = create_start_menu_shortcut();
        if (FAILED(shortcut)) OutputDebugStringW(L"Point & Translate: Start menu shortcut could not be created.\n");
        CoUninitialize();
    }
    DWORD code = start_application(settings);
    ReleaseMutex(mutex);
    CloseHandle(mutex);
    return (int)code;

directory_error:
    error_message(L"Cannot create the application folder.", install_root);
    return 1;
}
