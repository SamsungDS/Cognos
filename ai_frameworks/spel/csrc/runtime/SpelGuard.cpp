#include "SpelGuard.h"

namespace c10::spel {

// LITERALINCLUDE START: SPEL GUARD REGISTRATION
C10_REGISTER_GUARD_IMPL(PrivateUse1, SpelGuardImpl);
// LITERALINCLUDE END: SPEL GUARD REGISTRATION

} // namespace c10::spel
