import torch

import torch_spel._C  # type: ignore[misc]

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


def set_profiling_enabled(enabled: bool) -> None:
    r"""Toggle backend profiler collection across every spel device.

    Backends that implement ``SpelProfilerOps`` start/stop stamping device
    timestamps; backends without it are unaffected (host-clock degraded mode).
    """
    _lazy_init()
    torch_spel._C._set_profiling_enabled(bool(enabled))


class profile:
    r"""Context-manager that enables backend profiling for its scope.

    Wrap a profiled session so backends only pay the timestamp-collection cost
    while active::

        with torch.spel.profile(), torch.autograd.profiler.profile(
            use_device="spel"
        ) as prof:
            ...
    """

    def __enter__(self):
        set_profiling_enabled(True)
        return self

    def __exit__(self, type, value, traceback):
        set_profiling_enabled(False)
        return False


def copy_stats() -> dict:
    """Return H2D/D2H/D2D copy counts and bytes since the last reset_copy_stats()."""
    return torch_spel._C._get_copy_stats()


def reset_copy_stats() -> None:
    """Reset all copy counters to zero."""
    torch_spel._C._reset_copy_stats()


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
    "set_profiling_enabled",
    "profile",
    "copy_stats",
    "reset_copy_stats",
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
