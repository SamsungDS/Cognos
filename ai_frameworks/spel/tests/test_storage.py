# Owner(s): ["module: PrivateUse1"]

import _codecs
import io
import os
import tempfile
import unittest

import numpy

import torch
from torch.serialization import safe_globals
from torch.testing._internal.common_utils import (
    run_tests,
    skipIfTorchDynamo,
    TemporaryFileName,
    TestCase,
)


class TestStorage(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    @skipIfTorchDynamo("unsupported aten.is_pinned.default")
    def test_rewrapped_storage(self):
        """Test rewrapping pinned storage"""
        pinned_a = torch.randn(10).pin_memory()
        rewrapped_a = torch.tensor((), dtype=torch.float32).set_(
            pinned_a.untyped_storage()[2:],
            size=(5,),
            stride=(1,),
            storage_offset=0,
        )
        self.assertTrue(rewrapped_a.is_pinned())
        self.assertNotEqual(pinned_a.data_ptr(), rewrapped_a.data_ptr())


class TestSerialization(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    def test_serialization(self):
        """Test basic serialization and deserialization"""
        storage = torch.UntypedStorage(4, device=torch.device("{}:{}".format(self.backend, self.device_0)))
        self.assertEqual(
            torch.serialization.location_tag(storage),
            "{}:{}".format(self.backend, self.device_0),
        )

        storage = torch.UntypedStorage(4, device=torch.device("{}:{}".format(self.backend, self.device_0)))
        self.assertEqual(
            torch.serialization.location_tag(storage),
            "{}:{}".format(self.backend, self.device_0),
        )

        storage_cpu = torch.empty(4, 4).storage()
        storage_device = torch.serialization.default_restore_location(
            storage_cpu, "{}:{}".format(self.backend, self.device_0)
        )
        self.assertTrue(eval("storage_device.is_{}".format(self.backend)))

        tensor = torch.empty(3, 3, device="{}:{}".format(self.backend, self.device_0))
        self.assertEqual(torch._utils.get_tensor_metadata(tensor), {})
        metadata = {"version_number": True, "format_number": True}
        torch._utils.set_tensor_metadata(tensor, metadata)
        self.assertEqual(torch._utils.get_tensor_metadata(tensor), metadata)

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "data.pt")
            torch.save(tensor, path)

            tensor_device = torch.load(path)
            self.assertTrue(eval("tensor_device.is_{}".format(self.backend)))
            self.assertEqual(torch._utils.get_tensor_metadata(tensor_device), metadata)

            tensor_cpu = torch.load(path, map_location="cpu")
            self.assertFalse(eval("tensor_cpu.is_{}".format(self.backend)))
            self.assertEqual(torch._utils.get_tensor_metadata(tensor_cpu), {})

    @skipIfTorchDynamo()
    @unittest.skipIf(
        numpy.__version__ < "1.25",
        "versions < 1.25 serialize dtypes differently from how it's serialized in data_legacy_numpy",
    )
    def test_open_device_numpy_serialization(self):
        """
        This tests the legacy _rebuild_device_tensor_from_numpy serialization path
        """
        expected = torch.tensor(
            [[1, 2, 3], [4, 5, 6]],
            dtype=torch.float32,
            device="{}:{}".format(self.backend, self.device_0),
        )
        buf = io.BytesIO()
        torch.save({"x": expected}, buf)
        buf_data_legacy_numpy = io.BytesIO(buf.getvalue())

        with safe_globals(
            [
                (
                    (
                        numpy.core.multiarray._reconstruct,
                        "numpy.core.multiarray._reconstruct",
                    )
                    if numpy.__version__ >= "2.1"
                    else numpy.core.multiarray._reconstruct
                ),
                numpy.ndarray,
                numpy.dtype,
                _codecs.encode,
                numpy.dtypes.Float32DType,
            ]
        ):
            sd_loaded = torch.load(buf_data_legacy_numpy, weights_only=True)
            buf_data_legacy_numpy.seek(0)
            # Test map_location
            sd_loaded_cpu = torch.load(buf_data_legacy_numpy, weights_only=True, map_location="cpu")

        self.assertEqual(sd_loaded["x"].cpu(), expected.cpu())
        self.assertFalse(sd_loaded["x"].is_cpu)
        self.assertTrue(sd_loaded_cpu["x"].is_cpu)

    def test_open_device_cpu_serialization(self):
        default_protocol = torch.serialization.DEFAULT_PROTOCOL

        with unittest.mock.patch.object(torch._C, "_has_storage", return_value=False):
            x = torch.randn(2, 3)
            x_device = x.to("{}:{}".format(self.backend, self.device_0))
            sd = {"x": x_device}
            rebuild_func = x_device._reduce_ex_internal(default_protocol)[0]
            self.assertTrue(rebuild_func is torch._utils._rebuild_device_tensor_from_cpu_tensor)

            # Test map_location
            with TemporaryFileName() as f:
                torch.save(sd, f)
                sd_loaded = torch.load(f, weights_only=True)
                # Test map_location
                sd_loaded_cpu = torch.load(f, weights_only=True, map_location="cpu")
            self.assertFalse(sd_loaded["x"].is_cpu)
            self.assertEqual(sd_loaded["x"].cpu(), x)
            self.assertTrue(sd_loaded_cpu["x"].is_cpu)

            # Test metadata_only
            with TemporaryFileName() as f:
                with self.assertRaisesRegex(
                    RuntimeError,
                    "Cannot serialize tensors on backends with no storage under skip_data context manager",
                ):
                    with torch.serialization.skip_data():
                        torch.save(sd, f)

    def test_serialization_metadata_preservation(self):
        """Test that metadata is preserved during serialization"""
        tensor = torch.empty(3, 3, device="{}:{}".format(self.backend, self.device_0))
        metadata = {"version_number": True, "format_number": True}
        torch._utils.set_tensor_metadata(tensor, metadata)

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "data.pt")
            torch.save(tensor, path)

            loaded_tensor = torch.load(path)
            self.assertEqual(torch._utils.get_tensor_metadata(loaded_tensor), metadata)

    def test_serialization_map_location_cpu(self):
        """Test serialization with map_location to CPU"""
        tensor = torch.randn(3, 3, device="{}:{}".format(self.backend, self.device_0))

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "data.pt")
            torch.save(tensor, path)

            loaded_cpu = torch.load(path, map_location="cpu")
            self.assertTrue(loaded_cpu.is_cpu)
            self.assertEqual(loaded_cpu, tensor.cpu())

    def test_serialization_map_location_device(self):
        """Test serialization with map_location to specific device"""
        tensor = torch.randn(3, 3, device="{}:{}".format(self.backend, self.device_0))

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "data.pt")
            torch.save(tensor, path)

            loaded_device = torch.load(path, map_location="{}:{}".format(self.backend, self.device_1))
            self.assertEqual(loaded_device.device.index, self.device_1)
            self.assertEqual(loaded_device.cpu(), tensor.cpu())

    def test_serialization_storage_location_tag(self):
        """Test storage location tag"""
        storage = torch.UntypedStorage(4, device=torch.device("{}:{}".format(self.backend, self.device_1)))
        self.assertEqual(
            torch.serialization.location_tag(storage),
            "{}:{}".format(self.backend, self.device_1),
        )

        storage = torch.UntypedStorage(4, device=torch.device("{}:{}".format(self.backend, self.device_0)))
        self.assertEqual(
            torch.serialization.location_tag(storage),
            "{}:{}".format(self.backend, self.device_0),
        )

    def test_serialization_default_restore_location(self):
        """Test default restore location"""
        storage_cpu = torch.empty(4, 4).storage()

        storage_device0 = torch.serialization.default_restore_location(
            storage_cpu, "{}:{}".format(self.backend, self.device_0)
        )
        self.assertTrue(eval("storage_device0.is_{}".format(self.backend)))

        storage_device1 = torch.serialization.default_restore_location(
            storage_cpu, "{}:{}".format(self.backend, self.device_1)
        )
        self.assertTrue(eval("storage_device1.is_{}".format(self.backend)))


if __name__ == "__main__":
    run_tests()
