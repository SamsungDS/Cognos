#pragma once

#ifdef _WIN32
#define SPEL_EXPORT __declspec(dllexport)
#else
#define SPEL_EXPORT __attribute__((visibility("default")))
#endif
