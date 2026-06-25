#include "SpelRegistry.h"

#include <ATen/core/ATenGeneral.h>
#include <c10/util/Exception.h>
#include <c10/util/Logging.h>

#include <algorithm>
#include <array>
#include <iostream>
#include <stdexcept>

namespace spel {

// Definition of static thread_local member
thread_local int SpelRegistry::current_global_device_ = 0;

/* Helper function to validate that a backend implements mandatory memory APIs.
 * Checks for spel_device_count, spel_malloc, and spel_free. */
bool SpelRegistry::validate_backend_apis(
    const std::string& name,
    const SpelBackendDescriptor* desc) const {
  if (!desc->device_ops.spel_device_count) {
    TORCH_WARN(
        "Backend '",
        name,
        "' missing mandatory API: spel_device_count, skipping registration")
    return false;
  }

  if (!desc->memory_ops.spel_malloc) {
    TORCH_WARN(
        "Backend '",
        name,
        "' missing mandatory API: spel_malloc, skipping registration")
    return false;
  }

  if (!desc->memory_ops.spel_free) {
    TORCH_WARN(
        "Backend '",
        name,
        "' missing mandatory API: spel_free, skipping registration")
    return false;
  }

  if (!desc->memory_ops.spel_memcpy) {
    TORCH_WARN(
        "Backend '",
        name,
        "' missing mandatory API: spel_memcpy, skipping registration")
    return false;
  }

  if (!validate_profiler_ops(name, desc)) {
    return false;
  }

  return true;
}

/* The SpelProfilerOps contract is optional but all-or-nothing: a backend either
 * implements every field (real device timing) or leaves the whole struct NULL
 * (framework falls back to host-clock degraded mode). A partially filled table
 * is a programming error and is rejected like a missing mandatory API. */
bool SpelRegistry::validate_profiler_ops(
    const std::string& name,
    const SpelBackendDescriptor* desc) const {
  const SpelProfilerOps& ops = desc->profiler_ops;
  const std::array<bool, 6> set = {
      ops.prof_supported != nullptr,
      ops.prof_set_enabled != nullptr,
      ops.event_create != nullptr,
      ops.event_destroy != nullptr,
      ops.event_record != nullptr,
      ops.event_elapsed_ns != nullptr};
  const auto set_count = std::count(set.begin(), set.end(), true);

  if (const auto total = static_cast<std::ptrdiff_t>(set.size());
      set_count != 0 && set_count != total) {
    TORCH_WARN(
        "Backend '",
        name,
        "' has a partially-filled SpelProfilerOps table (",
        set_count,
        "/",
        total,
        " pointers set); it must implement all fields or none, "
        "skipping registration")
    return false;
  }

  return true;
}

/* Called by spel::initialize() — the only public entry point for startup.
 * register_fn is collect_all_backends() from the cmake-generated file.
 * Guaranteed to run the sequence exactly once across concurrent callers. */

void SpelRegistry::register_resolve_backends(Callback const& register_fn) {
  std::call_once(init_flag_, [this, register_fn]() {
    register_fn();
    initialize_backends();
  });
}

/* Called during collect_all_backends() to register each linked backend.
 * Must be called before initialize_backends(). */
void SpelRegistry::register_backend(
    const std::string& name,
    SpelBackendDescriptor* desc) {
  if (initialized_) {
    TORCH_WARN(
        "Cannot register backend '",
        name,
        "' after initialization has completed")
    return;
  }

  if (!desc) {
    TORCH_WARN("Cannot register backend '", name, "' with null descriptor")
    return;
  }

  // Validate mandatory APIs are implemented
  if (!validate_backend_apis(name, desc)) {
    LOG(WARNING) << "[torch_spel] Backend '" << name
                 << "' was not added due to missing mandatory APIs";
    return;
  }

  // Check if backend name already registered
  if (backends_.find(name) != backends_.end()) {
    TORCH_WARN("Backend '", name, "' already registered, skipping")
    return;
  }
  LOG(INFO) << "[torch_spel] Adding backend to registry map: " << name;

  // Store backend info. Device count is queried during initialize_backends()
  // and used locally to build the device map.
  backends_[name] = {desc, name};

  LOG(INFO) << "[torch_spel] Backend '" << name
            << "' succesfully added to map.";
}

/* Build the device array where vector index is global index and DeviceMapping
 * is the SpelBackendDescriptor and local device index pair. If the backend's
 * device_count call fails, skip device mapping and add the backend name to the
 * to_erase vector for removal from the backend map once this function completes
 */
void SpelRegistry::build_device_map(std::vector<std::string>& to_erase) {
  int global_index = 0;

  for (auto& [name, info] : backends_) {
    if (std::find(to_erase.begin(), to_erase.end(), name) != to_erase.end()) {
      continue;
    }
    int start_index = global_index;
    int device_count = 0;
    LOG(INFO) << "[torch_spel] Querying device_count for backend '" << name
              << "'";
    if (auto status =
            info.descriptor->device_ops.spel_device_count(&device_count);
        status != SPEL_STATUS_SUCCESS) {
      TORCH_WARN(
          "Failed to get device count for backend '",
          name,
          "', will not add to SPEL device mapping")
      // Call shutdown if available since init succeeded
      if (info.descriptor->shutdown != nullptr) {
        info.descriptor->shutdown();
      }
      to_erase.push_back(name);
      continue;
    }
    LOG(INFO) << "[torch_spel] Backend '" << name << "' has " << device_count
              << " devices to be added to global device map";

    for (int local_idx = 0; local_idx < device_count; ++local_idx) {
      device_map_.push_back({info.descriptor, local_idx});
      global_index++;
    }

    LOG(INFO) << "[torch_spel] Backend '" << name
              << "' mapped to global indices [" << start_index << ", "
              << global_index - 1 << "]";
  }
  global_device_count = global_index;
}

/* Initialize ALL registered backends and build the global device map.
 * Called once from register_resolve_backends().
 * Idempotent (no-op if already resolved). */
void SpelRegistry::initialize_backends() {
  if (initialized_) {
    TORCH_WARN("Backends already initialized")
    return;
  }

  if (backends_.empty()) {
    TORCH_WARN("No backends registered")
    initialized_ = true;
    return;
  }

  LOG(INFO) << "[torch_spel] Initializing SPEL backends";
  // Initialize each backend and query device count after init
  std::vector<std::string> to_erase;
  for (auto const& [name, info] : backends_) {
    LOG(INFO) << "[torch_spel] Running init function for backend '" << name
              << "'";
    // Call init first before querying device count
    if (info.descriptor->init != nullptr) {
      auto status = info.descriptor->init();
      if (status != SPEL_STATUS_SUCCESS) {
        TORCH_WARN("Failed to initialize backend '", name, "'")
        to_erase.push_back(name);
        // Continue with other backends
      } else {
        LOG(INFO) << "[torch_spel] Initialized backend '" << name
                  << "' successfully";
      }
    } else {
      LOG(INFO) << "[torch_spel] Backend '" << name << "'"
                << " has no init function, adding to map without calling init";
    }
  }

  LOG(INFO) << "[torch_spel] Building global device mapping";
  // Build device map after all backends are initialized
  build_device_map(to_erase);

  // Erase failed backends after iteration
  for (const auto& name : to_erase) {
    backends_.erase(name);
  }
  initialized_ = true;
  LOG(INFO)
      << "[torch_spel] Backend initialization and device mapping complete. Total devices: "
      << device_count();
}

/* Fast lookup: global device index → (backend, local index).
 * The device_map_ array is immutable after resolve_all_backends(),
 * so this is lock-free and safe to call from multiple threads. */
const DeviceMapping& SpelRegistry::lookup(int global_index) const {
  if (global_index < 0 || global_index >= global_device_count) {
    TORCH_CHECK(
        false,
        "[torch_spel] Invalid global device index: ",
        global_index,
        ". Valid range: [0, ",
        device_map_.size() - 1,
        "]");
  }

  return device_map_[global_index];
}

SpelBackendDescriptor* SpelRegistry::backend_for_global_idx(
    int global_index) const {
  if (global_index < 0 || global_index >= global_device_count) {
    return nullptr;
  }

  return device_map_[global_index].backend;
}

std::string SpelRegistry::backend_name_for_device(int global_index) const {
  if (global_index < 0 || global_index >= global_device_count) {
    return "";
  }

  const SpelBackendDescriptor* backend = device_map_[global_index].backend;
  return backend ? backend->backend_name : "";
}

int SpelRegistry::device_count() const {
  return global_device_count;
}

bool SpelRegistry::is_initialized() const {
  return initialized_;
}

void SpelRegistry::set_current_global_device(int global_idx) {
  if (global_idx < 0 || global_idx >= static_cast<int>(device_map_.size())) {
    TORCH_CHECK(
        false,
        "[torch_spel] Invalid global device index: ",
        global_idx,
        ". Valid range: [0, ",
        device_map_.size() - 1,
        "]");
  }

  // Set the device on the backend
  if (const auto& mapping = device_map_[global_idx];
      mapping.backend->device_ops.spel_set_device) {
    auto status =
        mapping.backend->device_ops.spel_set_device(mapping.local_idx);
    if (status != SPEL_STATUS_SUCCESS) {
      TORCH_WARN(
          "Failed to set device ",
          global_idx,
          " on backend '",
          mapping.backend->backend_name,
          "'")
    }
  }

  current_global_device_ = global_idx;
}

int SpelRegistry::get_current_global_device() const {
  return current_global_device_;
}

SpelRegistry& get_spel_registry() {
  static SpelRegistry instance;
  return instance;
}

} // namespace spel