#include <ATen/core/ATenGeneral.h>
#include <c10/util/Exception.h>

#include <iostream>
#include "SpelFunctions.h"
#include "SpelRegistry.h"

namespace c10::spel {

SPEL_EXPORT DeviceIndex device_count() noexcept {
  // initialize number of devices only once
  static int count = []() {
    try {
      auto const& registry = ::spel::get_spel_registry();
      auto result = registry.device_count();
      TORCH_CHECK(
          result <= std::numeric_limits<DeviceIndex>::max(),
          "Too many devices, DeviceIndex overflowed");
      return result;
    } catch (const Error& ex) {
      // We don't want to fail, but still log the warning
      // msg() returns the message without the stack trace
      TORCH_WARN("Device initialization: ", ex.msg())
      return 0;
    }
  }();
  return static_cast<DeviceIndex>(count);
}

SPEL_EXPORT DeviceIndex current_device() {
  auto const& registry = ::spel::get_spel_registry();
  return static_cast<DeviceIndex>(registry.get_current_global_device());
}

// LITERALINCLUDE START: SPEL set_device FUNCTION
SPEL_EXPORT void set_device(DeviceIndex device) {
  check_device_index(device);
  auto& registry = ::spel::get_spel_registry();
  registry.set_current_global_device(static_cast<int>(device));
}
// LITERALINCLUDE END: SPEL set_device FUNCTION

SPEL_EXPORT std::string get_spel_backend_name(DeviceIndex device) {
  check_device_index(device);
  auto const& registry = ::spel::get_spel_registry();
  return registry.backend_name_for_device(static_cast<int>(device));
}

SPEL_EXPORT DeviceIndex ExchangeDevice(DeviceIndex device) {
  auto& registry = ::spel::get_spel_registry();
  auto current = static_cast<DeviceIndex>(registry.get_current_global_device());

  if (device != current) {
    registry.set_current_global_device(static_cast<int>(device));
  }

  return current;
}

SPEL_EXPORT DeviceIndex maybe_exchange_device(DeviceIndex to_device) {
  check_device_index(to_device);
  return ExchangeDevice(to_device);
}
} // namespace c10::spel
