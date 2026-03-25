# Owner(s): ["module: PrivateUse1"]

import unittest

import torch
from torch.testing._internal.common_utils import run_tests, TestCase


class TestRNG(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel" & torch.spel, "cuda" & torch.cuda, etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()
    import torch_spel
    import torch.spel as torch_dev

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    def test_generator(self):
        """Test generator creation on device backend"""
        generator = torch.Generator(device="{}:{}".format(self.backend, self.device_1))
        self.assertEqual(generator.device.type, self.backend)
        self.assertEqual(generator.device.index, self.device_1)

    def test_rng_state(self):
        """Test RNG state get and set"""
        state = self.torch_dev.get_rng_state(0)
        self.torch_dev.set_rng_state(state, 0)

        # get/set current device state
        state = self.torch_dev.get_rng_state()
        self.torch_dev.set_rng_state(state)

    def test_manual_seed(self):
        """Test manual seed setting"""
        self.torch_dev.manual_seed_all(2024)
        self.assertEqual(self.torch_dev.initial_seed(), 2024)

        self.torch_dev.manual_seed(2026)
        self.assertEqual(self.torch_dev.initial_seed(), 2026)

    def test_generator_seed(self):
        """Test generator seed setting"""
        generator = torch.Generator(device="{}:{}".format(self.backend, self.device_0))
        generator.manual_seed(42)
        self.assertEqual(generator.initial_seed(), 42)

        generator = torch.Generator(device="{}:{}".format(self.backend, self.device_1))
        generator.manual_seed(100)
        self.assertEqual(generator.initial_seed(), 100)

    @unittest.skip("device backend does not implement per-device RNG yet")
    def test_generator_state(self):
        """Test generator state get/set"""
        generator = torch.Generator(device="{}:{}".format(self.backend, self.device_0))
        state = generator.get_state()

        # Generate some random numbers
        x1 = torch.randn(10, device="{}:{}".format(self.backend, self.device_0), generator=generator)

        # Set state back
        generator.set_state(state)
        x2 = torch.randn(10, device="{}:{}".format(self.backend, self.device_0), generator=generator)

        # Should produce same sequence
        self.assertEqual(x1, x2)

    @unittest.skip("device backend does not implement per-device RNG yet")
    def test_rng_state_consistency(self):
        """Test RNG state consistency across devices"""
        state0 = self.torch_dev.get_rng_state(0)
        state1 = self.torch_dev.get_rng_state(1)

        # States should be different for different devices
        self.assertNotEqual(state0, state1)

        # Setting state should work
        self.torch_dev.set_rng_state(state0, 0)
        restored_state = self.torch_dev.get_rng_state(0)
        self.assertEqual(state0, restored_state)

    def test_manual_seed_all(self):
        """Test manual_seed_all sets seed for all devices"""
        self.torch_dev.manual_seed_all(1234)

        # Check that seed is set
        seed = self.torch_dev.initial_seed()
        self.assertEqual(seed, 1234)

        # Test with different seed
        self.torch_dev.manual_seed_all(5678)
        seed = self.torch_dev.initial_seed()
        self.assertEqual(seed, 5678)

    @unittest.skip("device backend does not implement per-device RNG yet")
    def test_generator_different_devices(self):
        """Test generators on different devices"""
        gen0 = torch.Generator(device="{}:{}".format(self.backend, self.device_0))
        gen1 = torch.Generator(device="{}:{}".format(self.backend, self.device_1))

        gen0.manual_seed(1)
        gen1.manual_seed(1)

        x0 = torch.randn(10, device="{}:{}".format(self.backend, self.device_0), generator=gen0)
        x1 = torch.randn(10, device="{}:{}".format(self.backend, self.device_1), generator=gen1)

        # Should produce same sequence with same seed
        self.assertEqual(x0.cpu(), x1.cpu())


if __name__ == "__main__":
    run_tests()
