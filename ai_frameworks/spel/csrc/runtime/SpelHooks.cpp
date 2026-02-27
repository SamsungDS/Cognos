#include "SpelHooks.h"

// LITERALINCLUDE START: SPEL HOOK REGISTER
namespace c10::spel {

const static bool register_hook_flag [[maybe_unused]] = []() {
  at::RegisterPrivateUse1HooksInterface(new SpelHooksInterface());

  return true;
}();

} // namespace c10::spel
// LITERALINCLUDE END: SPEL HOOK REGISTER