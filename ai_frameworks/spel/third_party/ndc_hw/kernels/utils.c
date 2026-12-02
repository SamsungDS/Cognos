#include <sys/mman.h>
#include <sys/types.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>

#include "include/utils.h"

double now_us(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1e6 + (double)ts.tv_nsec * 1e-3;
}

void clflush(void *addr, unsigned long size)
{
    long line = CACHE_LINE_SIZE;
    uintptr_t start = ((uintptr_t)addr) & ~((uintptr_t)line - 1);
    uintptr_t end = (uintptr_t)addr + size;

    for (uintptr_t p = start; p < end; p += (uintptr_t)line)
    {
        __asm__ volatile("dc civac, %0" ::"r"((void *)p) : "memory");
    }

    __asm__ volatile("dsb ish" ::: "memory");
    __asm__ volatile("isb" ::: "memory");
}

uint64_t _align_down(uint64_t x, uint64_t a)
{
    return x & ~(a - 1);
}

uint64_t align_down(uint64_t x)
{
    return _align_down(x, DEFAULT_ALIGN);
}

uint64_t _align_up(uint64_t x, uint64_t a)
{
    return (x + a - 1) & ~(a - 1);
}

uint64_t align_up(uint64_t x)
{
    return _align_up(x, DEFAULT_ALIGN);
}

void *mmap_aligned(uint64_t offset, size_t size, int fd)
{
    uint64_t off_aligned = align_down(offset);
    size_t delta = (size_t)(offset - off_aligned);
    size_t len_aligned = (size_t)align_up(size + delta);
    void *aligned_ptr = mmap(NULL, len_aligned, PROT_READ | PROT_WRITE, MAP_SHARED, fd, (off_t)off_aligned);
    
    if (aligned_ptr == MAP_FAILED)
    {
        LOG_ERROR("mmap() fails.");
        return NULL;
    }
    
    void *ptr = (char *)aligned_ptr + delta;
    LOG_DEBUG("ptr: 0x%p\n", ptr);
    return ptr;
}