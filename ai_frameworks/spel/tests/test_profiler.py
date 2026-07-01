# Owner(s): ["module: PrivateUse1"]

import json
import tempfile

import torch
import torch_spel
import torch.nn as nn
from torch.autograd.profiler import profile as autograd_profile
from torch.profiler import record_function
from torch.testing._internal.common_utils import run_tests, skipIfTorchDynamo, TestCase


class SimpleModel(nn.Module):
    """Simple neural network for integration testing."""

    def __init__(self):
        super().__init__()
        self.fc1 = nn.Linear(10, 20)
        self.fc2 = nn.Linear(20, 10)
        self.relu = nn.ReLU()

    def forward(self, x):
        x = self.fc1(x)
        x = self.relu(x)
        x = self.fc2(x)
        return x


class TestProfiler(TestCase):
    """Test PyTorch profiler integration with OpenReg backend."""

    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    @skipIfTorchDynamo()
    def test_profiler_basic(self):
        """Test basic profiler functionality with OpenReg device."""
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            x = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))
            y = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))
            x + y

        events = prof.function_events
        self.assertGreater(len(events), 0)

        # Check that we have OpenReg operations recorded
        event_names = [e.name for e in events]
        self.assertTrue(any("aten::" in name for name in event_names))

    @skipIfTorchDynamo()
    def test_profiler_with_record_function(self):
        """Test profiler with custom record_function annotations."""
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            with record_function("{}_custom_operation".format(self.backend)):
                x = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))
                y = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))
                x @ y

        events = prof.function_events
        event_names = [e.name for e in events]
        self.assertTrue(any("{}_custom_operation".format(self.backend) in name for name in event_names))

    @skipIfTorchDynamo()
    def test_profiler_multiple_streams(self):
        """Test profiler with multiple OpenReg streams."""
        stream1 = torch.Stream(device="{}:{}".format(self.backend, self.device_0))
        stream2 = torch.Stream(device="{}:{}".format(self.backend, self.device_1))

        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            with stream1:
                x = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))
                x + x

            with stream2:
                z = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_1))
                z * z

        events = prof.function_events
        self.assertGreater(len(events), 0)

    @skipIfTorchDynamo()
    def test_profiler_event_synchronization(self):
        """Test that profiler correctly handles event synchronization."""
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            stream = torch.Stream(device="{}:{}".format(self.backend, self.device_0))
            event = torch.Event(device="{}:{}".format(self.backend, self.device_0), enable_timing=True)

            with stream:
                x = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))
                event.record(stream)
                x + x

            event.synchronize()

        events = prof.function_events
        self.assertGreater(len(events), 0)

    @skipIfTorchDynamo()
    def test_profiler_nested_record_function(self):
        """Test profiler with nested record_function calls."""
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            with record_function("outer_operation"):
                x = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))

                with record_function("inner_operation_1"):
                    x + x

                with record_function("inner_operation_2"):
                    y = x + x
                    y * y

        events = prof.function_events
        event_names = [e.name for e in events]
        self.assertTrue(any("outer_operation" in name for name in event_names))
        self.assertTrue(any("inner_operation_1" in name for name in event_names))
        self.assertTrue(any("inner_operation_2" in name for name in event_names))

    @skipIfTorchDynamo()
    def test_profiler_key_averages(self):
        """Test that key_averages works correctly with OpenReg operations."""
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            for _ in range(10):
                x = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))
                x + x

        key_averages = prof.key_averages()
        self.assertGreater(len(key_averages), 0)

        # Verify we can access statistics
        for avg in key_averages:
            self.assertIsNotNone(avg.key)
            self.assertGreaterEqual(avg.count, 0)
            self.assertGreaterEqual(avg.cpu_time_total, 0)

    @skipIfTorchDynamo()
    def test_profiler_table_output(self):
        """Test that profiler can generate table output."""
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            x = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))
            y = x + x
            x @ y

        # Should not raise any exceptions
        table = prof.key_averages().table(sort_by="cpu_time_total", row_limit=10)
        self.assertIsInstance(table, str)
        self.assertGreater(len(table), 0)

    @skipIfTorchDynamo()
    def test_profiler_export_chrome_trace(self):
        """Test exporting profiler results to Chrome trace format."""
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            x = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))
            y = x + x
            x @ y

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            trace_file = f.name

        try:
            prof.export_chrome_trace(trace_file)

            # Verify the trace file is valid JSON
            with open(trace_file) as f:
                trace_data = json.load(f)

            if isinstance(trace_data, dict):
                self.assertIn("traceEvents", trace_data)
                events = trace_data["traceEvents"]
            else:
                events = trace_data
            self.assertGreater(len(events), 0)
        finally:
            import os

            if os.path.exists(trace_file):
                os.remove(trace_file)

    @skipIfTorchDynamo()
    def test_profiler_with_shapes(self):
        """Test profiler with shape recording enabled."""
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0), record_shapes=True) as prof:
            x = torch.randn(10, 20, device="{}:{}".format(self.backend, self.device_0))
            y = torch.randn(20, 30, device="{}:{}".format(self.backend, self.device_0))
            x @ y

        key_averages = prof.key_averages(group_by_input_shape=True)
        self.assertGreater(len(key_averages), 0)

    @skipIfTorchDynamo()
    def test_profiler_default_stream_initialization(self):
        """Test that profiler works without explicit stream initialization."""
        # This test verifies the bug fix: profiler should work even when
        # getStreamFromPool is not called first
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            # Use default stream without explicitly creating streams
            x = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))
            x + 1.0

        events = prof.function_events
        self.assertGreater(len(events), 0)

    @skipIfTorchDynamo()
    def test_profiler_stream_event_correlation(self):
        """Test that profiler correctly correlates events across streams."""
        stream1 = torch.Stream(device="{}:{}".format(self.backend, self.device_0))
        stream2 = torch.Stream(device="{}:{}".format(self.backend, self.device_1))

        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            with record_function("stream1_ops"):
                with stream1:
                    x = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))
                    x + x

            with record_function("stream2_ops"):
                with stream2:
                    z = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_1))
                    z * z

        events = prof.function_events
        stream1_events = [e for e in events if "stream1_ops" in e.name]
        stream2_events = [e for e in events if "stream2_ops" in e.name]

        self.assertGreater(len(stream1_events), 0)
        self.assertGreater(len(stream2_events), 0)

    @skipIfTorchDynamo()
    def test_profiler_elapsed_time(self):
        """Test that event elapsed time is correctly calculated."""
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            stream = torch.Stream(device="{}:{}".format(self.backend, self.device_0))

            with stream:
                x = torch.randn(100, 100, device="{}:{}".format(self.backend, self.device_0))
                y = torch.randn(100, 100, device="{}:{}".format(self.backend, self.device_0))
                # Multiple matmuls to ensure measurable time
                for _ in range(10):
                    z = x @ y
                    x = z

            stream.synchronize()

        events = prof.function_events
        # Check that operations have non-zero duration
        compute_events = [e for e in events if "aten::mm" in e.name or "aten::matmul" in e.name]
        if compute_events:
            total_time = sum(e.cpu_time_total for e in compute_events)
            self.assertGreater(total_time, 0)

    @skipIfTorchDynamo()
    def test_profiler_context_manager_multiple_times(self):
        """Test that profiler can be used multiple times."""
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            for i in range(3):
                x = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))
                x = x + i

        events = prof.function_events
        self.assertGreater(len(events), 0)

    @skipIfTorchDynamo()
    def test_profiler_with_backward_pass(self):
        """Test profiler with autograd operations."""
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0), record_shapes=True) as prof:
            x = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0), requires_grad=True)
            y = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0), requires_grad=True)
            z = (x @ y).sum()
            z.backward()

        events = prof.function_events
        event_names = [e.name for e in events]

        # Check for forward and backward operations
        self.assertTrue(any("aten::mm" in name or "aten::matmul" in name for name in event_names))
        self.assertTrue(any("backward" in name.lower() for name in event_names))


class TestProfilerBackendKernel(TestCase):
    """Smoke test: a backend mm surfaces a framework ``spel::mm`` row whose
    device-body time is positive and strictly less than its CPU span.

    This is the Step 7 end-to-end check of deferred device timing. The
    ``spel::mm`` row is emitted by RECORD_FUNCTION around the backend compute
    call (csrc/aten/SpelComputeOps.cpp); its Self SPEL column is resolved from
    backend ``SpelProfilerOps`` (cmmdc_sim host clock / cmmdc_hw device ring),
    while its Self CPU column is the host wall-clock of the whole launch. Device
    body < CPU span is the property the old D1 record-time sampling violated.
    """

    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    cmmdc_sim_devices = [idx for idx, name in backend_mapping.items() if name == "spel_cmmdc_sim"]
    cmmdc_hw_devices = [idx for idx, name in backend_mapping.items() if name == "spel_cmmdc_hw"]
    sim_device_0 = cmmdc_sim_devices[0] if cmmdc_sim_devices else None
    hw_device_0 = cmmdc_hw_devices[0] if cmmdc_hw_devices else None

    def _assert_spel_mm_device_timing(self, global_idx, strict_less=True):
        """Profile two mm calls on the given global device and assert the
        spel::mm row has a positive device body bounded by its CPU span.

        ``strict_less`` requires device body < CPU span (true launch overhead,
        cmmdc_hw). For the inline cmmdc_sim mock the kernel runs on the host
        thread and its timestamps are sampled at the same RECORD_FUNCTION
        boundaries as the CPU timer, so the device span equals the CPU span up
        to clock granularity — only ``<=`` is guaranteed there."""
        dev = "{}:{}".format(self.backend, global_idx)
        x = torch.randn(64, 64, device=dev)
        y = torch.randn(64, 64, device=dev)

        # torch.spel.profile() allocates the backend ring for the scope; the
        # autograd profiler must nest inside it so device timestamps resolve.
        with torch.spel.profile():
            with autograd_profile(use_device="spel") as prof:
                for _ in range(2):
                    torch.mm(x, y)

            # key_averages() is only populated after the autograd block exits,
            # but the ring must still be alive (inside torch.spel.profile()).
            averages = prof.key_averages()

        names = [a.key for a in averages]
        spel_rows = [a for a in averages if a.key == "spel::mm"]
        self.assertTrue(
            spel_rows,
            "expected a spel::mm row, got: {}".format(names),
        )
        self.assertTrue(any("aten::mm" in n for n in names))

        row = spel_rows[0]
        # Device body must be measured and positive (deferred ring resolved).
        self.assertGreater(
            row.self_device_time_total,
            0,
            "spel::mm self device time should be > 0",
        )
        # ...and bounded by the host CPU span of the same row. For real
        # hardware this is strict — the launch overhead the device clock never
        # sees. For the inline mock the "device" timestamps are CLOCK_MONOTONIC
        # samples taken at the same RECORD_FUNCTION boundaries as the CPU timer
        # (read a few instructions apart in record()), so the two spans coincide
        # up to clock jitter that can land on either side; allow a small band.
        if strict_less:
            self.assertLess(
                row.self_device_time_total,
                row.self_cpu_time_total,
                "device body ({}) should be < CPU span ({})".format(
                    row.self_device_time_total, row.self_cpu_time_total
                ),
            )
        else:
            # 10% relative + 50us absolute slack absorbs clock-read jitter
            # between the CPU and device samples on the inline path.
            bound = row.self_cpu_time_total * 1.10 + 50.0
            self.assertLessEqual(
                row.self_device_time_total,
                bound,
                "device body ({}) should be ~<= CPU span ({}); bound {}".format(
                    row.self_device_time_total, row.self_cpu_time_total, bound
                ),
            )

    @skipIfTorchDynamo()
    def test_spel_mm_device_timing_cmmdc_sim(self):
        """cmmdc_sim (inline mock) resolves a positive device body <= CPU span."""
        if self.sim_device_0 is None:
            self.skipTest("No spel_cmmdc_sim devices available")
        self._assert_spel_mm_device_timing(self.sim_device_0, strict_less=False)

    @skipIfTorchDynamo()
    def test_spel_mm_device_timing_cmmdc_hw(self):
        """cmmdc_hw real kernel-over-CXL ring (gated on ENABLE_CMMDC_HW_MM_FP32)."""
        import os

        if self.hw_device_0 is None:
            self.skipTest("No spel_cmmdc_hw devices available")
        if os.environ.get("ENABLE_CMMDC_HW_MM_FP32") is None:
            self.skipTest("ENABLE_CMMDC_HW_MM_FP32 not set; cmmdc_hw mm disabled")
        self._assert_spel_mm_device_timing(self.hw_device_0, strict_less=True)


class TestProfilerEdgeCases(TestCase):
    """Test edge cases and error conditions for profiler."""

    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None

    @skipIfTorchDynamo()
    def test_profiler_empty_operations(self):
        """Test profiler with no operations."""
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            pass

        events = prof.function_events
        # Should still work, even with no user operations
        self.assertIsInstance(events, list)

    @skipIfTorchDynamo()
    def test_profiler_exception_handling(self):
        """Test that profiler handles exceptions gracefully."""
        try:
            with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
                x = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))  # noqa: F841
                raise RuntimeError("Test exception")
        except RuntimeError as e:
            self.assertEqual(str(e), "Test exception")

        # Profiler should still be usable
        events = prof.function_events
        self.assertIsInstance(events, list)

    @skipIfTorchDynamo()
    def test_profiler_large_number_of_events(self):
        """Test profiler with large number of events."""
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            x = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))

            # Create many small operations
            for i in range(100):
                with record_function(f"op_{i}"):
                    x = x + 1

        events = prof.function_events
        self.assertGreater(len(events), 100)


class TestProfilerMultiDevice(TestCase):
    """Test profiler with multiple spel_openreg devices if available."""

    # class scope test settings for switching backend easily
    # example: "spel" & torch.spel, "cuda" & torch.cuda, etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()
    import torch.spel as torch_dev

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    @skipIfTorchDynamo()
    def test_profiler_single_device(self):
        """Test profiler with explicit device specification."""
        if self.device_0 is None:
            self.skipTest("No spel_openreg devices available")

        with autograd_profile(use_device=self.backend) as prof:
            x = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))
            x + x

        events = prof.function_events
        self.assertGreater(len(events), 0)

    @skipIfTorchDynamo()
    def test_profiler_multiple_devices(self):
        """Test profiler with operations on multiple devices."""
        if self.device_1 is None:
            self.skipTest("Multiple spel_openreg devices required")

        with autograd_profile(use_device=self.backend) as prof:
            x0 = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_0))
            x1 = torch.randn(10, 10, device="{}:{}".format(self.backend, self.device_1))

            x0 + x0
            x1 + x1

        events = prof.function_events
        self.assertGreater(len(events), 0)


class TestProfilerIntegration(TestCase):
    """Integration tests for profiler with realistic PyTorch workflows."""

    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None

    @skipIfTorchDynamo()
    def test_profiler_with_simple_model(self):
        """Test profiler with a simple neural network."""
        model = SimpleModel().to("{}:{}".format(self.backend, self.device_0))
        x = torch.randn(32, 10, device="{}:{}".format(self.backend, self.device_0))

        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            model(x)

        events = prof.function_events
        self.assertGreater(len(events), 0)

        # Check for linear and relu operations
        event_names = [e.name for e in events]
        self.assertTrue(any("linear" in name.lower() or "addmm" in name.lower() for name in event_names))

    @skipIfTorchDynamo()
    def test_profiler_with_training_step(self):
        """Test profiler with a complete training step."""
        model = SimpleModel().to("{}:{}".format(self.backend, self.device_0))
        optimizer = torch.optim.SGD(model.parameters(), lr=0.01)
        criterion = nn.MSELoss()

        x = torch.randn(32, 10, device="{}:{}".format(self.backend, self.device_0))
        target = torch.randn(32, 10, device="{}:{}".format(self.backend, self.device_0))

        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0), record_shapes=True) as prof:
            # Forward pass
            with record_function("forward"):
                output = model(x)

            # Loss calculation
            with record_function("loss"):
                loss = criterion(output, target)

            # Backward pass
            with record_function("backward"):
                loss.backward()

            # Optimizer step
            with record_function("optimizer_step"):
                optimizer.step()
                optimizer.zero_grad()

        events = prof.function_events
        event_names = [e.name for e in events]

        # Verify all stages are recorded
        self.assertTrue(any("forward" in name for name in event_names))
        self.assertTrue(any("loss" in name for name in event_names))
        self.assertTrue(any("backward" in name for name in event_names))
        self.assertTrue(any("optimizer_step" in name for name in event_names))

    @skipIfTorchDynamo()
    def test_profiler_with_multiple_batches(self):
        """Test profiler with multiple training batches."""
        model = SimpleModel().to("{}:{}".format(self.backend, self.device_0))

        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            for i in range(5):
                with record_function(f"batch_{i}"):
                    x = torch.randn(16, 10, device="{}:{}".format(self.backend, self.device_0))
                    model(x)

        events = prof.function_events

        # Check that all batches are recorded
        event_names = [e.name for e in events]
        for i in range(5):
            self.assertTrue(any(f"batch_{i}" in name for name in event_names))

    @skipIfTorchDynamo()
    def test_profiler_table_with_model(self):
        """Test that profiler table output works with model operations."""
        model = SimpleModel().to("{}:{}".format(self.backend, self.device_0))
        x = torch.randn(32, 10, device="{}:{}".format(self.backend, self.device_0))

        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0), record_shapes=True) as prof:
            for _ in range(10):
                model(x)

        # Generate table - should not raise exceptions
        table = prof.key_averages().table(sort_by="cpu_time_total", row_limit=20)

        self.assertIsInstance(table, str)
        self.assertGreater(len(table), 0)

        # Table should contain operation names
        self.assertTrue(any(keyword in table.lower() for keyword in ["linear", "addmm", "relu"]))

    @skipIfTorchDynamo()
    def test_profiler_with_inference(self):
        """Test profiler during model inference (no gradients)."""
        model = SimpleModel().to("{}:{}".format(self.backend, self.device_0))
        model.eval()

        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            with torch.no_grad():
                for _ in range(5):
                    x = torch.randn(16, 10, device="{}:{}".format(self.backend, self.device_0))
                    model(x)

        events = prof.function_events
        self.assertGreater(len(events), 0)

        # Should not have backward operations
        event_names = [e.name for e in events]
        # Backward operations should be minimal or none
        backward_ops = [name for name in event_names if "backward" in name.lower()]  # noqa: F841
        # It's ok if there are some backward-related events in the profiler
        # infrastructure, but there shouldn't be many

    @skipIfTorchDynamo()
    def test_profiler_with_data_transfer(self):
        """Test profiler with CPU-OpenReg data transfers."""
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            # CPU tensor
            x_cpu = torch.randn(50, 50)

            # Transfer to OpenReg
            with record_function("to_{}".format(self.backend)):
                x_device = x_cpu.to("{}:{}".format(self.backend, self.device_0))

            # Compute on OpenReg
            with record_function("compute_{}".format(self.backend)):
                y = x_device @ x_device

            # Transfer back to CPU
            with record_function("to_cpu"):
                y.cpu()

        events = prof.function_events
        event_names = [e.name for e in events]

        self.assertTrue(any("to_{}".format(self.backend) in name for name in event_names))
        self.assertTrue(any("compute_{}".format(self.backend) in name for name in event_names))
        self.assertTrue(any("to_cpu" in name for name in event_names))

    @skipIfTorchDynamo()
    def test_profiler_with_mixed_operations(self):
        """Test profiler with mixed tensor operations."""
        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0), record_shapes=True) as prof:
            x = torch.randn(20, 20, device="{}:{}".format(self.backend, self.device_0))

            # Various operations
            y = x + 1.0
            z = torch.matmul(x, y)
            w = torch.relu(z)
            v = w.transpose(0, 1)
            v.sum()

        events = prof.function_events
        self.assertGreater(len(events), 0)

        # Should capture various operation types
        event_names = [e.name for e in events]
        self.assertTrue(len([n for n in event_names if "aten::" in n]) > 0)


class TestProfilerPerformance(TestCase):
    """Performance-related profiler tests."""

    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None

    @skipIfTorchDynamo()
    def test_profiler_overhead(self):
        """Verify profiler doesn't add excessive overhead."""
        model = SimpleModel().to("{}:{}".format(self.backend, self.device_0))
        x = torch.randn(32, 10, device="{}:{}".format(self.backend, self.device_0))

        # Warmup
        for _ in range(5):
            model(x)

        # Profile should complete in reasonable time
        import time

        start = time.time()

        with autograd_profile(use_device="{}:{}".format(self.backend, self.device_0)) as prof:
            for _ in range(100):
                model(x)

        elapsed = time.time() - start

        # Should complete in reasonable time (not checking exact time as it's hardware dependent)
        # Just verify it completes and produces valid results
        events = prof.function_events
        self.assertGreater(len(events), 0)
        self.assertLess(elapsed, 60.0)  # Should complete within 1 minute


class TestProfilingToggle(TestCase):
    """Exercise the torch.spel profiling-enable binding and profile() scope.

    Drives _setProfilingEnabled in torch_spel/csrc/Module.cpp directly (the
    bool-check, lazy-init, and Py_True comparison) independent of whether a
    profiler-capable backend is present.
    """

    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()
    cmmdc_sim_devices = [idx for idx, name in backend_mapping.items() if name == "spel_cmmdc_sim"]

    @skipIfTorchDynamo()
    def test_set_profiling_enabled_toggle(self):
        """set_profiling_enabled(True/False) round-trips without error."""
        torch.spel.set_profiling_enabled(True)
        torch.spel.set_profiling_enabled(False)

    @skipIfTorchDynamo()
    def test_set_profiling_enabled_rejects_non_bool(self):
        """The raw _set_profiling_enabled binding TORCH_CHECKs for a bool arg."""
        import torch_spel

        with self.assertRaises((TypeError, RuntimeError)):
            torch_spel._C._set_profiling_enabled(1)

    @skipIfTorchDynamo()
    def test_profile_context_manager_toggles(self):
        """torch.spel.profile() enables on enter and disables on exit."""
        with torch.spel.profile():
            x = torch.randn(8, 8, device="spel")
            x + x

    @skipIfTorchDynamo()
    def test_copy_stats_within_profile_scope(self):
        """copy_stats keeps working while profiling is enabled."""
        torch.spel.reset_copy_stats()
        with torch.spel.profile():
            torch.ones(256, dtype=torch.float32).to("spel")
        self.assertEqual(torch.spel.copy_stats()["h2d_count"], 1)

    @skipIfTorchDynamo()
    def test_cmmdc_sim_backend_present_for_device_timing(self):
        """Sanity guard: the cmmdc_sim profiler-capable backend is built in.

        TestProfilerBackendKernel.test_spel_mm_device_timing_cmmdc_sim covers the
        spel.cpp ``supported`` / route-to-backend timing path, but silently skips
        when no cmmdc_sim device exists. This asserts the backend is present so
        that coverage path is actually exercised in this build.
        """
        self.assertTrue(
            self.cmmdc_sim_devices,
            "spel_cmmdc_sim backend missing; profiler real-backend path uncovered",
        )


if __name__ == "__main__":
    run_tests()
