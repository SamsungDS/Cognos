import torch
import torch_spel  # noqa: F401
import torch.spel as spel
from torch.testing._internal.common_utils import run_tests, TestCase


ELEM = 1024
BYTES = ELEM * 4  # float32

ZERO_STATS = {
    "h2d_count": 0,
    "d2h_count": 0,
    "d2d_count": 0,
    "h2d_bytes": 0,
    "d2h_bytes": 0,
    "d2d_bytes": 0,
}


class TestCopyStats(TestCase):
    """Exercise torch.spel.copy_stats() / reset_copy_stats().

    These drive the _getCopyStats and _resetCopyStats bindings in
    torch_spel/csrc/Module.cpp, including every per-key dict entry.
    """

    def setUp(self):
        spel.reset_copy_stats()

    def test_stats_dict_shape(self):
        """copy_stats() returns a dict with all six keys (every set() lambda)."""
        stats = spel.copy_stats()
        self.assertIsInstance(stats, dict)
        self.assertEqual(set(stats.keys()), set(ZERO_STATS.keys()))

    def test_baseline_zeros(self):
        """After reset, all counters and byte totals are zero."""
        self.assertEqual(spel.copy_stats(), ZERO_STATS)

    def test_h2d(self):
        """Host->device copy increments h2d_count/bytes only."""
        torch.ones(ELEM, dtype=torch.float32).to("spel")
        stats = spel.copy_stats()
        self.assertEqual(stats["h2d_count"], 1)
        self.assertEqual(stats["h2d_bytes"], BYTES)
        self.assertEqual(stats["d2h_count"], 0)
        self.assertEqual(stats["d2h_bytes"], 0)

    def test_d2h(self):
        """Device->host copy increments d2h_count/bytes."""
        t = torch.ones(ELEM, dtype=torch.float32).to("spel")
        spel.reset_copy_stats()
        _ = t.cpu()
        stats = spel.copy_stats()
        self.assertEqual(stats["d2h_count"], 1)
        self.assertEqual(stats["d2h_bytes"], BYTES)

    def test_d2d(self):
        """Same-device clone increments d2d_count/bytes only."""
        t = torch.ones(ELEM, dtype=torch.float32).to("spel")
        spel.reset_copy_stats()
        _ = t.clone()
        stats = spel.copy_stats()
        self.assertEqual(stats["d2d_count"], 1)
        self.assertEqual(stats["d2d_bytes"], BYTES)
        self.assertEqual(stats["h2d_count"], 0)
        self.assertEqual(stats["d2h_count"], 0)

    def test_reset_clears(self):
        """reset_copy_stats() returns all counters to zero."""
        torch.ones(ELEM, dtype=torch.float32).to("spel")
        self.assertGreater(spel.copy_stats()["h2d_count"], 0)
        spel.reset_copy_stats()
        self.assertEqual(spel.copy_stats(), ZERO_STATS)

    def test_accumulation(self):
        """Counts and bytes accumulate across multiple copies."""
        for _ in range(5):
            torch.ones(ELEM, dtype=torch.float32).to("spel")
        stats = spel.copy_stats()
        self.assertEqual(stats["h2d_count"], 5)
        self.assertEqual(stats["h2d_bytes"], 5 * BYTES)


if __name__ == "__main__":
    run_tests()
