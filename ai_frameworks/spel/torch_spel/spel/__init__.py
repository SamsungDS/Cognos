import torch

import torch_spel._C  # type: ignore[misc]

from . import meta  # noqa: F401
from .amp import get_amp_supported_dtype  # noqa: F401


_initialized = False
_is_in_bad_fork = getattr(torch_spel._C, "_isInBadFork", lambda: False)


class device:
    r"""Context-manager that changes the selected device.

    Args:
        device (torch.device or int): device index to select. It's a no-op if
            this argument is a negative integer or ``None``.
    """

    def __init__(self, device):
        self.idx = torch.accelerator._get_device_index(device, optional=True)
        self.prev_idx = -1

    def __enter__(self):
        self.prev_idx = torch_spel._C._exchangeDevice(self.idx)

    def __exit__(self, type, value, traceback):
        self.idx = torch_spel._C._set_device(self.prev_idx)
        return False


def is_available():
    return True


def device_count() -> int:
    return torch_spel._C._get_device_count()


def current_device():
    return torch_spel._C._get_device()


def get_backend_name(device) -> str:
    if device >= 0:
        return torch_spel._C._get_backend_name(device)


def get_backend_mapping() -> dict:
    return torch_spel._C._get_backend_mapping()


# LITERALINCLUDE START: PYTHON SET DEVICE FUNCTION
def set_device(device) -> None:
    if device >= 0:
        torch_spel._C._set_device(device)


# LITERALINCLUDE END: PYTHON SET DEVICE FUNCTION


def init():
    _lazy_init()


def is_initialized():
    return _initialized and not _is_in_bad_fork()


def _lazy_init():
    global _initialized
    if is_initialized():
        return
    if _is_in_bad_fork():
        raise RuntimeError(
            "Cannot re-initialize Spel in forked subprocess. To use Spel with "
            "multiprocessing, you must use the 'spawn' start method"
        )
    torch_spel._C._init()
    _initialized = True


from .random import *  # noqa: F403


__all__ = [
    "device",
    "device_count",
    "current_device",
    "get_backend_name",
    "get_backend_mapping",
    "set_device",
    "initial_seed",
    "is_available",
    "init",
    "is_initialized",
    "random",
    "manual_seed",
    "manual_seed_all",
    "get_rng_state",
    "set_rng_state",
]
