#ifndef UTILS_H
#define UTILS_H

#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <time.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DEFAULT_ALIGN (1UL << 21) // 2MB
#define CACHE_LINE_SIZE (64)
#define DAX_PATH "/dev/dax0.0"
#define LOG_PATH "/devmgmt/log_"
#define CXL_BASE_ADDR (0x0)

extern FILE *log_fp;

#define LOG_DEBUG(fmt, ...)                                      \
    do                                                           \
    {                                                            \
        if (log_fp)                                              \
        {                                                        \
            fprintf(log_fp, "[DEBUG] " fmt "\n", ##__VA_ARGS__); \
            fflush(log_fp);                                      \
        }                                                        \
    } while (0)

#define LOG_ERROR(fmt, ...)                                      \
    do                                                           \
    {                                                            \
        if (log_fp)                                              \
        {                                                        \
            fprintf(log_fp, "[ERROR] " fmt "\n", ##__VA_ARGS__); \
            fflush(log_fp);                                      \
        }                                                        \
    } while (0)

double now_us(void);
void clflush(void *addr, unsigned long size);
uint64_t _align_down(uint64_t x, uint64_t a);
uint64_t align_down(uint64_t x);
uint64_t _align_up(uint64_t x, uint64_t a);
uint64_t align_up(uint64_t x);
void *mmap_aligned(uint64_t offset, size_t size, int fd);

#ifdef __cplusplus
}
#endif

#endif // UTILS_H