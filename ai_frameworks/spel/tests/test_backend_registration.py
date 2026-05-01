# Owner(s): ["module: PrivateUse1"]

import torch
from torch.testing._internal.common_utils import run_tests, TestCase


class TestBackendRegistration(TestCase):
    """Test backend registration functionality."""

    # class scope test settings for switching backend easily
    # example: "spel" & torch.spel, "cuda" & torch.cuda, etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    def test_device_count(self):
        """Test that device count is reported correctly."""
        # The openreg backend has 2 devices
        count = torch.spel.device_count()
        self.assertEqual(count, 6)  # 4 cmmdc_sim devices + 2 openreg devices

    def test_get_set_device(self):
        """Test getting and setting current device."""
        # Set device to 0
        torch.spel.set_device(0)
        current = torch.spel.current_device()
        self.assertEqual(current, 0)

        # Set device to 1
        torch.spel.set_device(1)
        current = torch.spel.current_device()
        self.assertEqual(current, 1)

    def test_tensor_creation(self):
        """Test creating tensors on different devices."""
        # Create tensor on device 0
        torch.spel.set_device(0)
        x = torch.randn(10, device="spel:0")
        self.assertEqual(x.device, torch.device("spel:0"))

        # Create tensor on device 1
        torch.spel.set_device(1)
        y = torch.randn(10, device="spel:1")
        self.assertEqual(y.device, torch.device("spel:1"))

    def test_memory_allocation(self):
        """Test memory allocation on different devices."""
        # Allocate on device 0
        torch.spel.set_device(0)
        x = torch.empty(100, device="spel:0")
        self.assertEqual(x.device, torch.device("spel:0"))

        # Allocate on device 1
        torch.spel.set_device(1)
        y = torch.empty(100, device="spel:1")
        self.assertEqual(y.device, torch.device("spel:1"))

    def test_device_out_of_bounds(self):
        """Test that out-of-bounds device indices raise errors."""
        # Try to set invalid device (index 2 is out of bounds for 2 devices)
        index_invalid = 100
        count = torch.spel.device_count()
        with self.assertRaisesRegex(
            RuntimeError,
            r"The device index is out of range. It must be in \[0, {cnt}\), but got {i}."
            .format(cnt=count, i=index_invalid),
        ):
            torch.spel.set_device(index_invalid)

        # Try to create tensor on invalid device
        with self.assertRaisesRegex(RuntimeError, r"Invalid global device index: {i}. Valid range: \[0, {cnt}\]"
                                    .format(i=index_invalid, cnt=count-1)):
            torch.empty(10, device="spel:{}".format(index_invalid))

    def test_backend_initialization(self):
        """Test that backends are initialized correctly."""
        # This test verifies that the initialization happened without errors
        # by checking that basic operations work
        count = torch.spel.device_count()
        self.assertEqual(count, 6)  # 4 cmmdc_sim devices + 2 openreg devices

        # Try a simple operation
        x = torch.randn(10, device="spel:0")
        y = x + 1
        self.assertEqual(y.device, x.device)

    def test_get_backend_mapping(self):
        """Test that get_backend_mapping returns correct mapping."""
        mapping = torch.spel.get_backend_mapping()

        # Verify it returns a dict
        self.assertIsInstance(mapping, dict)

        # Verify mapping has correct number of entries
        device_count = torch.spel.device_count()
        self.assertEqual(len(mapping), device_count)

        # Verify all keys are valid device indices
        for device_idx in range(device_count):
            self.assertIn(device_idx, mapping)
            # Verify all values are strings
            self.assertIsInstance(mapping[device_idx], str)
            # Verify backend name starts with "spel_"
            self.assertTrue(
                mapping[device_idx].startswith("spel_"),
                f"Backend name '{mapping[device_idx]}' should start with 'spel_'",
            )

    def test_get_backend_name_valid_device(self):
        """Test get_backend_name with valid device indices."""
        device_count = torch.spel.device_count()

        for device_idx in range(device_count):
            backend_name = torch.spel.get_backend_name(device_idx)

            # Verify return type is string
            self.assertIsInstance(backend_name, str)

            # Verify backend name starts with "spel_"
            self.assertTrue(
                backend_name.startswith("spel_"),
                f"Backend name '{backend_name}' should start with 'spel_'",
            )

    def test_get_backend_name_consistency_with_mapping(self):
        """Test that get_backend_name matches get_backend_mapping."""
        mapping = torch.spel.get_backend_mapping()

        for device_idx in mapping.keys():
            individual_name = torch.spel.get_backend_name(device_idx)
            mapping_name = mapping[device_idx]
            self.assertEqual(
                individual_name,
                mapping_name,
                f"get_backend_name({device_idx}) should match mapping[{device_idx}]",
            )

    def test_get_backend_name_out_of_bounds(self):
        """Test that get_backend_name raises error for out-of-bounds device."""
        device_count = torch.spel.device_count()

        # Test device index too high
        with self.assertRaisesRegex(
            RuntimeError,
            r"The device index is out of range. It must be in \[0, "
            + str(device_count)
            + r"\), but got "
            + str(device_count)
            + r"\.",
        ):
            torch.spel.get_backend_name(device_count)

        # Test device index way out of bounds
        with self.assertRaisesRegex(
            RuntimeError,
            r"The device index is out of range. It must be in \[0, " + str(device_count) + r"\), but got 100.",
        ):
            torch.spel.get_backend_name(100)

    def test_get_backend_name_negative_device(self):
        """Test that get_backend_name returns None for negative device index."""
        # The Python wrapper returns None for negative indices (no-op behavior)
        self.assertIsNone(torch.spel.get_backend_name(-1))
        self.assertIsNone(torch.spel.get_backend_name(-10))

    def test_get_backend_mapping_is_not_empty(self):
        """Test that get_backend_mapping returns non-empty dict when backends are available."""
        # This test documents expected behavior when backends are properly configured
        mapping = torch.spel.get_backend_mapping()
        self.assertGreater(len(mapping), 0, "Backend mapping should not be empty")


if __name__ == "__main__":
    run_tests()
