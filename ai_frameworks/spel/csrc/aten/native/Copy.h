#pragma once

#include "Common.h"

namespace at::native::spel {

at::Tensor _copy_from(
    const at::Tensor& self,
    const at::Tensor& dst,
    bool non_blocking);

at::Tensor _copy_from_and_resize(const at::Tensor& self, const at::Tensor& dst);

} // namespace at::native::spel