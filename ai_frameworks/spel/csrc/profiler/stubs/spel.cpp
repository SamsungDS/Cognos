#include <sstream>

#include <c10/core/DeviceGuard.h>
#include <c10/util/ApproximateClock.h>
#include <c10/util/irange.h>
#include <torch/csrc/profiler/stubs/base.h>
#include <torch/csrc/profiler/util.h>

#include <include/openreg.h>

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

struct SpelMethods : public ProfilerStubs {
  void record(
      c10::DeviceIndex* device,
      ProfilerVoidEventStub* event,
      int64_t* cpu_ns) const override {
    auto stream = c10::spel::getCurrentSpelStream();

    // Get current device if requested
    if (device) {
      *device = c10::spel::current_device();
    }

    // Create Spel event
    orEvent_t spel_event_ptr{nullptr};
    TORCH_SPEL_CHECK(orEventCreateWithFlags(&spel_event_ptr, orEventEnableTiming));
    *event = std::shared_ptr<orEvent>(spel_event_ptr, [](orEvent_t ptr) {
      orEventDestroy(ptr);
    });

    // Record CPU timestamp if requested
    if (cpu_ns) {
      *cpu_ns = c10::getTime();
    }

    // Record event on stream
    TORCH_SPEL_CHECK(orEventRecord(spel_event_ptr, stream.stream()));
  }

  float elapsed(
      const ProfilerVoidEventStub* event_,
      const ProfilerVoidEventStub* event2_) const override {
    // Cast to shared_ptr<orEvent> - similar to CUDA's ProfilerEventStub cast
    auto event = reinterpret_cast<const std::shared_ptr<orEvent>*>(event_);
    auto event2 = reinterpret_cast<const std::shared_ptr<orEvent>*>(event2_);

    // Check if events are valid
    if (!event || !(*event) || !event2 || !(*event2)) {
      return 0.0f;
    }

    TORCH_SPEL_CHECK(orEventSynchronize(event->get()));
    TORCH_SPEL_CHECK(orEventSynchronize(event2->get()));

    float ms = 0;
    TORCH_SPEL_CHECK(orEventElapsedTime(&ms, event->get(), event2->get()));
    // Convert milliseconds to microseconds
    return ms * 1000.0f;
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
    TORCH_SPEL_CHECK(orDeviceSynchronize());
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
