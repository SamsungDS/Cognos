/* CMMDC simulator backend logging infrastructure
 * Provides verbose logging controlled by environment variable
 */

#ifndef CMMDC_SIM_LOGGING_H
#define CMMDC_SIM_LOGGING_H

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Logging state - initialized from environment on first use */
extern int cmmdc_sim_verbose;

/* Initialize logging from environment variable SPEL_CMMDC_SIM_VERBOSE */
static inline void cmmdc_sim_log_init(void) {
  if (cmmdc_sim_verbose == -1) {
    const char* env_val = getenv("SPEL_CMMDC_SIM_VERBOSE");
    cmmdc_sim_verbose =
        (env_val != nullptr && strcmp(env_val, "1") == 0) ? 1 : 0;
  }
}

/* Log macros - only produce output when verbose mode is enabled */
#define CMMDC_SIM_LOG(fmt, ...)                                                \
  do {                                                                         \
    if (cmmdc_sim_verbose) {                                                   \
      fprintf(stderr, "[cmmdc_sim] %s(): " fmt "\n", __func__, ##__VA_ARGS__); \
    }                                                                          \
  } while (0)

#define CMMDC_SIM_LOG_FUNC()                           \
  do {                                                 \
    if (cmmdc_sim_verbose) {                           \
      fprintf(stderr, "[cmmdc_sim] %s()\n", __func__); \
    }                                                  \
  } while (0)

#endif /* CMMDC_SIM_LOGGING_H */
