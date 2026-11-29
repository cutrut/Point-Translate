/* Exercise the same stable Python embedding ABI on the available Linux host. */
#include <dlfcn.h>
#include <locale.h>
#include <stdio.h>
#include <stdlib.h>
#include <wchar.h>

typedef void (*set_text_function)(const wchar_t *);
typedef int (*main_function)(int, wchar_t **);

static wchar_t *wide(const char *text) {
    size_t count = mbstowcs(NULL, text, 0);
    if (count == (size_t)-1) return NULL;
    wchar_t *result = calloc(count + 1, sizeof(wchar_t));
    if (result) mbstowcs(result, text, count + 1);
    return result;
}

int main(int argc, char **argv) {
    if (argc != 5 && argc != 6) return 120;
    setlocale(LC_ALL, "");
    void *library = dlopen(argv[1], RTLD_NOW | RTLD_GLOBAL);
    if (!library) { fprintf(stderr, "%s\n", dlerror()); return 121; }
    set_text_function program = (set_text_function)dlsym(library, "Py_SetProgramName");
    set_text_function home = (set_text_function)dlsym(library, "Py_SetPythonHome");
    main_function run = (main_function)dlsym(library, "Py_Main");
    if (!program || !home || !run) return 122;
    wchar_t *python = wide(argv[2]);
    wchar_t *prefix = wide(argv[3]);
    wchar_t *script = wide(argv[4]);
    if (!python || !prefix || !script) return 123;
    program(python);
    home(prefix);
    wchar_t *arguments[] = {python, L"-u", script, L"--settings", NULL};
    int result = run(argc == 6 ? 4 : 3, arguments);
    const char *status = getenv("POINT_TRANSLATE_EXIT_CODE");
    const char *marker = getenv("TEST_HOST_RETURN_MARKER");
    if (marker) {
        FILE *report = fopen(marker, "w");
        if (report) {
            fprintf(report, "returned=%d;status=%s", result, status ? status : "missing");
            fclose(report);
        }
    }
    if (result == 0 && status) result = atoi(status);
    free(python); free(prefix); free(script);
    return result;
}
