#include <Python.h>

#ifdef _WIN32
#define SPEL_EXPORT __declspec(dllexport)
#else
#define SPEL_EXPORT __attribute__((visibility("default")))
#endif

extern SPEL_EXPORT PyObject* initSpelModule(void);

#ifdef __cplusplus
extern "C"
#endif

    SPEL_EXPORT PyObject*
    PyInit__C(void);

PyMODINIT_FUNC PyInit__C(void) {
  return initSpelModule();
}
