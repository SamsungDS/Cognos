/* NDC simulator backend logging infrastructure
 * Provides verbose logging controlled by environment variable
 */

#ifndef NDC_SIM_LOGGING_H
#define NDC_SIM_LOGGING_H

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Logging state - initialized from environment on first use */
extern int ndc_sim_verbose;

/* Initialize logging from environment variable SPEL_NDC_SIM_VERBOSE */
static inline void ndc_sim_log_init(void) {
  if (ndc_sim_verbose == -1) {
    const char* env_val = getenv("SPEL_NDC_SIM_VERBOSE");
    ndc_sim_verbose =
        (env_val != nullptr && strcmp(env_val, "1") == 0) ? 1 : 0;
  }
}

/* Log macros - only produce output when verbose mode is enabled */
#define NDC_SIM_LOG(fmt, ...)                                                \
  do {                                                                         \
    if (ndc_sim_verbose) {                                                   \
      fprintf(stderr, "[ndc_sim] %s(): " fmt "\n", __func__, ##__VA_ARGS__); \
    }                                                                          \
  } while (0)

#define NDC_SIM_LOG_FUNC()                           \
  do {                                                 \
    if (ndc_sim_verbose) {                           \
      fprintf(stderr, "[ndc_sim] %s()\n", __func__); \
    }                                                  \
  } while (0)

#endif /* NDC_SIM_LOGGING_H */
