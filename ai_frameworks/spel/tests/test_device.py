# Owner(s): ["module: PrivateUse1"]

import pytest
import multiprocessing

import torch
import torch_spel
from torch.testing._internal.common_dtype import get_all_dtypes
from torch.testing._internal.common_utils import run_tests, skipIfWindows, TestCase


class TestDevice(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel" & torch.spel, "cuda" & torch.cuda, etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()
    import torch.spel as torch_dev

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    def test_device_count(self):
        """Test device count query"""
        count = torch.accelerator.device_count()
        self.assertEqual(count, 6)

    def test_device_switch(self):
        """Test switching between devices"""
        torch.accelerator.set_device_index(1)
        self.assertEqual(torch.accelerator.current_device_index(), 1)

        torch.accelerator.set_device_index(0)
        self.assertEqual(torch.accelerator.current_device_index(), 0)

    def test_device_context(self):
        """Test device context manager"""
        device = torch.accelerator.current_device_index()
        with torch.accelerator.device_index(None):
            self.assertEqual(torch.accelerator.current_device_index(), device)
        self.assertEqual(torch.accelerator.current_device_index(), device)

        with torch.accelerator.device_index(1):
            self.assertEqual(torch.accelerator.current_device_index(), 1)
        self.assertEqual(torch.accelerator.current_device_index(), device)

    def test_invalid_device_index(self):
        """Test error handling for invalid device index"""
        with self.assertRaisesRegex(RuntimeError, "The device index is out of range"):
            torch.accelerator.set_device_index(100)

    def test_device_capability(self):
        capability = torch.accelerator.get_device_capability("{}:{}".format(self.backend, self.device_0))
        supported_dtypes = capability["supported_dtypes"]
        expected_dtypes = get_all_dtypes(include_complex32=True, include_qint=True)

        self.assertTrue(all(dtype in supported_dtypes for dtype in expected_dtypes))

    def test_device_properties(self):
        """Test device properties"""
        device = torch.device("{}:{}".format(self.backend, self.device_0))
        self.assertEqual(device.type, self.backend)
        self.assertEqual(device.index, self.device_0)

        device = torch.device(self.backend)
        self.assertEqual(device.type, self.backend)
        self.assertIsNone(device.index)

    def test_tensor_device(self):
        """Test tensor device assignment"""
        x = torch.randn(2, 3, device=self.backend)
        self.assertEqual(x.device.type, self.backend)

        x = torch.randn(2, 3, device="{}:{}".format(self.backend, self.device_1))
        self.assertEqual(x.device.type, self.backend)
        self.assertEqual(x.device.index, self.device_1)

    def test_device_guard(self):
        """Test device guard context manager"""
        original_device = torch.accelerator.current_device_index()

        with torch.accelerator.device_index(self.device_1):
            self.assertEqual(torch.accelerator.current_device_index(), self.device_1)

        self.assertEqual(torch.accelerator.current_device_index(), original_device)

    def test_device_switch_persistence(self):
        """Test that device switch persists across operations"""
        old_index = torch.accelerator.current_device_index()
        try:
            torch.accelerator.set_device_index(self.device_1)

            x = torch.randn(2, 3, device=self.backend)
            self.assertEqual(x.device.index, self.device_1)

            y = torch.randn(3, 3, device=self.backend)
            self.assertEqual(y.device.index, self.device_1)
        finally:
            # reset default device index
            torch.accelerator.set_device_index(old_index)

    def test_device_count_consistency(self):
        """Test device count consistency"""
        count = torch.accelerator.device_count()
        self.assertEqual(count, 6)

        # Test that we can access all devices
        for i in range(count):
            torch.accelerator.set_device_index(i)
            self.assertEqual(torch.accelerator.current_device_index(), i)

    @skipIfWindows(msg="Fork not available on Windows")
    def test_device_poison_fork(self):
        # First, initialize in the parent process
        self.torch_dev.init()

        def child(q):
            try:
                # Second, try to initialize in the child process
                self.torch_dev.init()
            except Exception as e:
                q.put(e)

        ctx = multiprocessing.get_context("fork")
        q = ctx.Queue()
        p = ctx.Process(target=child, args=(q,))
        p.start()
        p.join()

        self.assertTrue(not q.empty())

        exc = q.get()
        with self.assertRaisesRegex(
            RuntimeError,
            (
                "Cannot re-initialize Spel in forked subprocess. "
                "To use Spel with multiprocessing, you must use the 'spawn' start method"
            ),
        ):
            raise exc


if __name__ == "__main__":
    run_tests()
