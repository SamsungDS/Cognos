import sys

import torch


if sys.platform == "win32":
    from ._utils import _load_dll_libraries

    _load_dll_libraries()
    del _load_dll_libraries

_initialized = False

def _initialize():
    global _initialized
    if _initialized:
        return
    _initialized = True
    torch.utils.rename_privateuse1_backend("openreg")
    torch._register_device_module("openreg", torch_openreg.openreg)
    torch.utils.generate_methods_for_privateuse1_backend(for_storage=True)
    
import torch_openreg._C  # type: ignore[misc]
import torch_openreg.openreg

_initialize()


# LITERALINCLUDE START: AUTOLOAD
def _autoload():
    # It is a placeholder function here to be registered as an entry point.
    pass


# LITERALINCLUDE END: AUTOLOAD
