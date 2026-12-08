#include <c10/core/DeviceGuard.h>
#include <c10/util/ApproximateClock.h>
#include <c10/util/irange.h>
#include <torch/csrc/profiler/stubs/base.h>
#include <torch/csrc/profiler/util.h>

#include <memory>

#include "SpelRegistry.h"
#include "runtime/SpelFunctions.h"
#include "runtime/SpelStream.h"

namespace torch::profiler::impl {
namespace {

void spelCheck(orError_t result, const char* file, int line) {
  if (result != orSuccess) {
    std::stringstream ss;
    ss << file << ":" << line << ": ";
    if (result == orErrorNotReady) {
      ss << "Spel operation not ready";
    } else {
      ss << "Spel error: " << result;
    }
    TORCH_CHECK(false, ss.str());
  }
}
#define TORCH_SPEL_CHECK(result) spelCheck(result, __FILE__, __LINE__)

// Framework-owned wrapper around an opaque backend event.
//
// The backend event handle (backend_ev) stays fully opaque across the C-ABI:
// it carries no shared header, so the framework cannot inspect it. Instead this
// wrapper records which backend owns the event (backend_global_idx) so
// elapsed() can route resolution back to that backend's event_elapsed_ns.
//
// degraded == true means the owning backend has no profiler_ops (or reported
// prof_supported == 0): there is no backend_ev and timing falls back to the
// host clock sampled at record time. host_ns is always captured so the host
// subtraction is available as a safety net even for real events (e.g. when the
// backend's event_elapsed_ns returns a negative error).
//
// Owns the opaque backend event for its lifetime: the destructor releases
// backend_ev via the owning backend's event_destroy, so the enclosing
// shared_ptr<void> drives cleanup and the framework never hand-manages the
// event. Move-only — copying would alias backend_ev and double-free it.
struct SpelProfilerEvent {
  int backend_global_idx;
  bool degraded;
  void* backend_ev;
  int64_t host_ns;
  std::function<void(void*)> destroy; // null for degraded events

  SpelProfilerEvent(
      int global,
      bool degraded_,
      void* ev,
      int64_t host,
      const std::function<void(void*)>& destroy_)
      : backend_global_idx(global),
        degraded(degraded_),
        backend_ev(ev),
        host_ns(host),
        destroy(destroy_) {}

  SpelProfilerEvent(const SpelProfilerEvent&) = delete;
  SpelProfilerEvent& operator=(const SpelProfilerEvent&) = delete;

  ~SpelProfilerEvent() {
    if (destroy != nullptr && backend_ev != nullptr)
      destroy(backend_ev);
  }
};

struct SpelMethods : public ProfilerStubs {
  void record(
      c10::DeviceIndex* device,
      ProfilerVoidEventStub* event,
      int64_t* cpu_ns) const override {
    const int64_t now = c10::getTime();
    if (cpu_ns)
      *cpu_ns = now;

    auto const& registry = ::spel::get_spel_registry();
    const int global = registry.get_current_global_device();
    if (device)
      *device = static_cast<c10::DeviceIndex>(global);

    const auto& mapping = registry.lookup(global);
    const SpelBackendDescriptor* backend = mapping.backend;
    const int local = mapping.local_idx;
    const SpelProfilerOps& ops = backend->profiler_ops;

    const bool supported =
        ops.prof_supported != nullptr && ops.prof_supported(local) != 0;

    if (supported) {
      // Real deferred event: mark a position in the device's execution order.
      // event_record is cheap/non-blocking; resolution is deferred to
      // elapsed().
      void* backend_ev = ops.event_create(local);
      ops.event_record(backend_ev, local);

      *event = std::make_shared<SpelProfilerEvent>(
          global, /*degraded=*/false, backend_ev, now, ops.event_destroy);
    } else {
      // Degraded host-clock pseudo-event for backends with no profiler_ops.
      *event = std::make_shared<SpelProfilerEvent>(
          global, /*degraded=*/true, nullptr, now, /*destroy=*/nullptr);
    }
  }

  float elapsed(
      const ProfilerVoidEventStub* event_,
      const ProfilerVoidEventStub* event2_) const override {
    if (!event_ || !*event_ || !event2_ || !*event2_) {
      return 0.f;
    }
    const auto* start = static_cast<const SpelProfilerEvent*>(event_->get());
    const auto* end = static_cast<const SpelProfilerEvent*>(event2_->get());

    int64_t ns = -1;
    if (const bool route_to_backend = !start->degraded && !end->degraded &&
            start->backend_global_idx == end->backend_global_idx;
        route_to_backend) {
      auto const& registry = ::spel::get_spel_registry();
      const SpelBackendDescriptor* backend =
          registry.lookup(start->backend_global_idx).backend;
      ns = backend->profiler_ops.event_elapsed_ns(
          start->backend_ev, end->backend_ev);
    }

    // Degraded events, cross-backend pairs, or a backend error (negative ns)
    // fall back to the host clock sampled at record time.
    if (ns < 0) {
      ns = end->host_ns - start->host_ns;
      if (ns < 0)
        ns = 0;
    }

    // Microseconds, matching the base-class / CUDA stub convention.
    return static_cast<float>(ns) / 1000.0f;
  }

  void mark(const char* name) const override {
    // Spel doesn't have built-in annotation support like NVTX
    // This is a no-op for KINETO_PRIVATEUSE1_FALLBACK mode
    // PRIVATEUSE1 mode will use Spel defined `enter()` and `exit()` instead
  }

  void rangePush(const char* name) const override {
    // Spel doesn't have built-in annotation support like NVTX
    // This is a no-op for KINETO_PRIVATEUSE1_FALLBACK mode
    // PRIVATEUSE1 mode will use Spel defined `enter()` and `exit()` instead
  }

  void rangePop() const override {
    // Spel doesn't have built-in annotation support like NVTX
    // This is a no-op for KINETO_PRIVATEUSE1_FALLBACK mode
    // PRIVATEUSE1 mode will use Spel defined `enter()` and `exit()` instead
  }

  void onEachDevice(std::function<void(int)> op) const override {
    c10::DeviceGuard device_guard(c10::DeviceType::PrivateUse1);
    int device_count = c10::spel::device_count();
    for (const auto i : c10::irange(device_count)) {
      device_guard.set_index(static_cast<signed char>(i));
      op(i);
    }
  }

  void synchronize() const override {
    // Per-device drain loop. Execution is currently synchronous: every kernel
    // blocks to completion at launch, so there is nothing to drain and each
    // iteration is a no-op. This loop should be the single drop-in point for
    // async readiness — when launches stop blocking, the backend's synchronize
    // op is invoked here per device before any event is resolved.
    auto const& registry = ::spel::get_spel_registry();
    const int count = registry.device_count();
    for (int global = 0; global < count; ++global) {
      const auto& mapping = registry.lookup(global);
      (void)
          mapping; // backend->synchronize(mapping.local_idx) when the op exists
    }
  }

  bool enabled() const override {
    return true;
  }
};

struct RegisterSpelMethods {
  RegisterSpelMethods() {
    static SpelMethods methods;
    registerPrivateUse1Methods(&methods);
  }
};
const RegisterSpelMethods reg;

} // namespace
} // namespace torch::profiler::impl
