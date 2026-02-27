# Owner(s): ["module: PrivateUse1"]

import types
import unittest

import torch
from torch.testing._internal.common_utils import run_tests, skipIfTorchDynamo, TestCase


class TestBackendModule(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc. 
    backend = "spel"
    def test_backend_module_name(self):
        """Test backend module name query and renaming"""
        self.assertEqual(torch._C._get_privateuse1_backend_name(), self.backend)
        # backend can be renamed to the same name multiple times
        torch.utils.rename_privateuse1_backend(self.backend)
        with self.assertRaisesRegex(RuntimeError, "has already been set"):
            torch.utils.rename_privateuse1_backend("dev")

    def test_backend_module_registration(self):
        """Test backend module registration error handling"""

        def generate_faked_module():
            return types.ModuleType("fake_module")

        with self.assertRaisesRegex(RuntimeError, "Expected one of cpu"):
            torch._register_device_module("dev", generate_faked_module())
        with self.assertRaisesRegex(RuntimeError, "The runtime module of"):
            torch._register_device_module(self.backend, generate_faked_module())

    def test_backend_module_function(self):
        """Test backend module function access"""
        with self.assertRaisesRegex(RuntimeError, "Try to call torch.spel"):
            torch.utils.backend_registration._get_custom_mod_func("func_name_")
        self.assertTrue(
            torch.utils.backend_registration._get_custom_mod_func("device_count")() == 2
        )

    def test_backend_module_function_error_handling(self):
        """Test error handling for backend module functions"""
        # Test non-existent function
        with self.assertRaisesRegex(RuntimeError, "Try to call torch.spel"):
            torch.utils.backend_registration._get_custom_mod_func("non_existent_func")

        # Test valid function
        device_count = torch.utils.backend_registration._get_custom_mod_func(
            "device_count"
        )
        self.assertIsNotNone(device_count)


class TestBackendProperty(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc. 
    backend = "spel"
    def test_backend_generate_methods(self):
        """Test backend method generation"""
        with self.assertRaisesRegex(RuntimeError, "The custom device module of"):
            torch.utils.generate_methods_for_privateuse1_backend()

        self.assertTrue(hasattr(torch.Tensor, "is_{}".format(self.backend)))
        self.assertTrue(hasattr(torch.Tensor, self.backend))
        self.assertTrue(hasattr(torch.TypedStorage, "is_{}".format(self.backend)))
        self.assertTrue(hasattr(torch.TypedStorage, self.backend))
        self.assertTrue(hasattr(torch.UntypedStorage, "is_{}".format(self.backend)))
        self.assertTrue(hasattr(torch.UntypedStorage, self.backend))
        self.assertTrue(hasattr(torch.nn.Module, self.backend))
        self.assertTrue(hasattr(torch.nn.utils.rnn.PackedSequence, "is_{}".format(self.backend)))
        self.assertTrue(hasattr(torch.nn.utils.rnn.PackedSequence, self.backend))

    def test_backend_tensor_methods(self):
        """Test backend tensor methods"""
        x = torch.empty(4, 4)
        self.assertFalse(eval("x.is_{}".format(self.backend)))

        y = eval("x.{}(torch.device(self.backend))".format(self.backend))
        self.assertTrue(eval("y.is_{}".format(self.backend)))
        z = eval("x.{d}(torch.device(\"{d}:0\"))".format(d=self.backend))
        self.assertTrue(eval("z.is_{}".format(self.backend)))
        n = eval("x.{}(0)".format(self.backend))
        self.assertTrue(eval("n.is_{}".format(self.backend)))

    @unittest.skip("Need to support Parameter in spel")
    def test_backend_module_methods(self):
        """Test backend module methods (currently skipped)"""

        class FakeModule(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.x = torch.nn.Parameter(torch.randn(3, 3))

            def forward(self):
                pass

        module = FakeModule()
        self.assertEqual(module.x.device.type, "cpu")
        eval("module.{}()".format(self.backend))  # type: ignore[misc]
        self.assertEqual(module.x.device.type, self.backend)

    @unittest.skip("Need to support untyped_storage")
    def test_backend_storage_methods(self):
        """Test backend storage methods (currently skipped)"""
        x = torch.empty(4, 4)

        x_cpu = x.storage()
        self.assertFalse(eval("x_cpu.is_{}".format(self.backend)))
        x_device = eval("x_cpu.{}()".format(self.backend))
        self.assertTrue(eval("x_device.is_{}".format(self.backend)))

        y = torch.empty(4, 4)

        y_cpu = y.untyped_storage()
        self.assertFalse(eval("y_cpu.is_{}".format(self.backend)))
        y_device = eval("y_cpu.{}()".format(self.backend))
        self.assertTrue(eval("y_device.is_{}".format(self.backend)))

    def test_backend_packed_sequence_methods(self):
        """Test backend PackedSequence methods"""
        x = torch.rand(5, 3)
        y = torch.tensor([1, 1, 1, 1, 1])

        z_cpu = torch.nn.utils.rnn.PackedSequence(x, y)
        self.assertFalse(eval("z_cpu.is_{}".format(self.backend)))

        z_device = eval("z_cpu.{}()".format(self.backend))
        self.assertTrue(eval("z_device.is_{}".format(self.backend)))

    def test_backend_packed_sequence_properties(self):
        """Test PackedSequence backend properties"""
        x = torch.rand(5, 3)
        y = torch.tensor([1, 1, 1, 1, 1])

        z_cpu = torch.nn.utils.rnn.PackedSequence(x, y)
        self.assertFalse(eval("z_cpu.is_{}".format(self.backend)))

        z_device = eval("z_cpu.{}()".format(self.backend))
        self.assertTrue(eval("z_device.is_{}".format(self.backend)))

        # Test that data is on correct device
        self.assertTrue(eval("z_device.data.is_{}".format(self.backend)))

    def test_backend_tensor_methods_different_devices(self):
        """Test tensor methods with different device indices"""
        x = torch.empty(4, 4)

        y0 = eval("x.{}(0)".format(self.backend))
        self.assertTrue(eval("y0.is_{}".format(self.backend)))
        self.assertEqual(y0.device.index, 0)

        y1 = eval("x.{}(1)".format(self.backend))
        self.assertTrue(eval("y1.is_{}".format(self.backend)))
        self.assertEqual(y1.device.index, 1)

        y_none = eval("x.{d}(torch.device(\"{d}\"))".format(d=self.backend))
        self.assertTrue(eval("y_none.is_{}".format(self.backend)))


class TestTensorType(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel" & torch.spel, "cuda" & torch.cuda, etc. 
    backend = "spel"
    import torch_spel
    import torch.spel as torch_dev
    def test_backend_tensor_type(self):
        """Test tensor type string representation for different dtypes"""
        dtypes_map = {
            torch.bool: "torch.{}.BoolTensor".format(self.backend),
            torch.double: "torch.{}.DoubleTensor".format(self.backend),
            torch.float32: "torch.{}.FloatTensor".format(self.backend),
            torch.half: "torch.{}.HalfTensor".format(self.backend),
            torch.int32: "torch.{}.IntTensor".format(self.backend),
            torch.int64: "torch.{}.LongTensor".format(self.backend),
            torch.int8: "torch.{}.CharTensor".format(self.backend),
            torch.short: "torch.{}.ShortTensor".format(self.backend),
            torch.uint8: "torch.{}.ByteTensor".format(self.backend),
        }

        for dtype, str in dtypes_map.items():
            x = torch.empty(4, 4, dtype=dtype, device=self.backend)
            self.assertTrue(x.type() == str)

    # Note that all dtype-d Tensor objects here are only for legacy reasons
    # and should NOT be used.
    @skipIfTorchDynamo()
    def test_backend_type_methods(self):
        """Test backend type methods for tensor and storage"""
        # Tensor
        tensor_cpu = torch.randn([8]).float()
        self.assertEqual(tensor_cpu.type(), "torch.FloatTensor")

        tensor_device = eval("tensor_cpu.{}()".format(self.backend))
        self.assertEqual(tensor_device.type(), "torch.{}.FloatTensor".format(self.backend))

        # Storage
        storage_cpu = tensor_cpu.storage()
        self.assertEqual(storage_cpu.type(), "torch.FloatStorage")

        tensor_device = eval("tensor_cpu.{}()".format(self.backend))
        storage_device = tensor_device.storage()
        self.assertEqual(storage_device.type(), "torch.storage.TypedStorage")

        class CustomFloatStorage:
            @property
            def __module__(self):
                return "torch." + torch._C._get_privateuse1_backend_name()

            @property
            def __name__(self):
                return "FloatStorage"

        try:
            self.torch_dev.FloatStorage = CustomFloatStorage()
            self.assertEqual(storage_device.type(), "torch.{}.FloatStorage".format(self.backend))

            # test custom int storage after defining FloatStorage
            tensor_device = eval("tensor_cpu.int().{}()".format(self.backend))
            storage_device = tensor_device.storage()
            self.assertEqual(storage_device.type(), "torch.storage.TypedStorage")
        finally:
            self.torch_dev.FloatStorage = None

    def test_backend_storage_type_consistency(self):
        """Test storage type consistency"""
        tensor = torch.randn(4, 4, device=self.backend)
        storage = tensor.storage()

        # Storage should be on same device
        self.assertTrue(eval("storage.is_{}".format(self.backend)))

        # Test storage size
        self.assertEqual(storage.size(), tensor.numel())


if __name__ == "__main__":
    run_tests()
