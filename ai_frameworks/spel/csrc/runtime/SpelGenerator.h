#include <ATen/CPUGeneratorImpl.h>
#include <ATen/core/GeneratorForPrivateuseone.h>

#include <c10/core/Device.h>

#include "SpelFunctions.h"

namespace c10::spel {
class SpelGeneratorImpl : public at::CPUGeneratorImpl {
 public:
  explicit SpelGeneratorImpl(c10::DeviceIndex device_index) {
    device_ = c10::Device(c10::DeviceType::PrivateUse1, device_index);
    key_set_ = c10::DispatchKeySet(c10::DispatchKey::PrivateUse1);
  }
  ~SpelGeneratorImpl() override = default;
};

const at::Generator& getDefaultSpelGenerator(
    c10::DeviceIndex device_index = -1);

} // namespace c10::spel
