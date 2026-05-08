# Owner(s): ["module: PrivateUse1"]

import collections
import functools
import unittest

import torch
from torch.nn.attention import SDPBackend
from torch.testing._internal.common_nn import NNTestCase
from torch.testing._internal.common_utils import run_tests, skipIfTorchDynamo, TestCase


SDPAShape = collections.namedtuple("Sdpa_Shape", ["batch", "num_heads", "seq_len", "head_dim"])


class TestFactory(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    def test_empty(self):
        """Test empty tensor creation"""
        x = torch.empty(3, device="{}:{}".format(self.backend, self.device_0))
        self.assertEqual(x.device.type, self.backend)
        self.assertEqual(x.shape, torch.Size([3]))

        x = torch.empty(
            [2, 3, 4, 5],
            device="{}:{}".format(self.backend, self.device_0),
            names=["N", "C", "H", "W"],
        )
        self.assertEqual(x.device.type, self.backend)
        self.assertEqual(x.shape, torch.Size([2, 3, 4, 5]))

        with torch._subclasses.fake_tensor.FakeTensorMode():
            x = torch.empty(3, 3, device="{}:{}".format(self.backend, self.device_0))
            y = torch.empty(3, 3, device="{}:{}".format(self.backend, self.device_0))
            z = x + y
            self.assertEqual(z.device.type, self.backend)
            self.assertEqual(z.shape, torch.Size([3, 3]))

    def test_zeros(self):
        """Test zeros tensor creation"""
        y = torch.zeros(3, device="{}:{}".format(self.backend, self.device_0))
        self.assertEqual(y.device.type, self.backend)
        self.assertEqual(y.shape, torch.Size([3]))

    def test_tensor(self):
        """Test tensor creation from empty tuple"""
        z = torch.tensor((), device="{}:{}".format(self.backend, self.device_0))
        self.assertEqual(z.device.type, self.backend)
        self.assertEqual(z.shape, torch.Size([0]))


class TestCopy(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    def test_copy_same_device(self):
        """Test copy operation on same device"""
        a = torch.ones(10, device="{}:{}".format(self.backend, self.device_0)).clone()
        self.assertEqual(a, torch.ones(10, device="{}:{}".format(self.backend, self.device_0)))

    def test_cross_device_copy(self):
        """Test copy operation across CPU and device"""
        a = torch.rand(10)
        b = a.to(device="{}:{}".format(self.backend, self.device_0)).add(2).to(device="cpu")
        self.assertEqual(b, a + 2)

    def test_cross_diff_devices_copy(self):
        """Test copy operation across different devices"""
        a = (
            torch.ones(10, device="{}:{}".format(self.backend, self.device_0))
            .to(device="{}:{}".format(self.backend, self.device_1))
            .to(device="cpu")
        )
        self.assertEqual(a, torch.ones(10))


class TestOps(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    def test_masked_select(self):
        """Test masked_select operation"""
        tensor_cpu = torch.randn(10)
        tensor_device = tensor_cpu.to(device="{}:{}".format(self.backend, self.device_0))
        mask = tensor_device.gt(0)
        out = torch.masked_select(tensor_device, mask)

        self.assertEqual(out, tensor_cpu.masked_select(tensor_cpu.gt(0)))

    def test_expand(self):
        """Test tensor expand operation"""
        x = torch.tensor([[1], [2], [3]], device="{}:{}".format(self.backend, self.device_0))
        y = x.expand(3, 2)
        self.assertEqual(y.to(device="cpu"), torch.tensor([[1, 1], [2, 2], [3, 3]]))
        self.assertEqual(x.data_ptr(), y.data_ptr())

    def test_resize(self):
        """Test tensor resize operation"""
        tensor_cpu = torch.randn([4, 4])

        tensor_device = tensor_cpu.to("{}:{}".format(self.backend, self.device_0))
        self.assertTrue(tensor_device.size() == torch.Size([4, 4]))

        storage_device = tensor_device.storage()
        self.assertTrue(storage_device.size() == 16)

        tensor_device.resize_(2, 2, 2, 2)
        self.assertTrue(tensor_device.size() == torch.Size([2, 2, 2, 2]))

        storage_device = tensor_device.storage()
        self.assertTrue(storage_device.size() == 16)

    def test_printing(self):
        """Test tensor printing"""
        a = torch.ones(20, device="{}:{}".format(self.backend, self.device_0))
        print(a)


class TestSTUB(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    @unittest.skip("Skipping abs stub test, not registering abs stub anymore")
    def test_backend_dispatchstub(self):
        """Test backend dispatch stub for abs operation"""
        x_cpu = torch.randn(2, 2, 3, dtype=torch.float32, device="cpu")
        x_device = x_cpu.to("{}:{}".format(self.backend, self.device_0))

        y_cpu = torch.abs(x_cpu)
        y_device = torch.abs(x_device)
        self.assertEqual(y_cpu, y_device.cpu())

        o_cpu = torch.randn(2, 2, 6, dtype=torch.float32, device="cpu")
        o_device = o_cpu.to("{}:{}".format(self.backend, self.device_0))
        # output operand with resize flag is False in TensorIterator.
        torch.abs(x_cpu, out=o_cpu[:, :, 0:6:2])
        torch.abs(x_device, out=o_device[:, :, 0:6:2])
        self.assertEqual(o_cpu, o_device.cpu())

        # output operand with resize flag is True in TensorIterator and
        # convert output to contiguous tensor in TensorIterator.
        torch.abs(x_cpu, out=o_cpu[:, :, 0:6:3])
        torch.abs(x_device, out=o_device[:, :, 0:6:3])
        self.assertEqual(o_cpu, o_device.cpu())


@unittest.skip("Skipping all quantization tests")
class TestQuantization(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    def test_quantize(self):
        """Test quantization per tensor"""
        x = torch.randn(
            3,
            4,
            5,
            dtype=torch.float32,
            device="{}:{}".format(self.backend, self.device_0),
        )
        quantized_tensor = torch.quantize_per_tensor(x, 0.1, 10, torch.qint8)
        self.assertEqual(
            quantized_tensor.device,
            torch.device("{}:{}".format(self.backend, self.device_0)),
        )
        self.assertEqual(quantized_tensor.dtype, torch.qint8)


@unittest.skip("Skipping all Autograd tests")
class TestAutogradFunction(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    def test_compile_autograd_function_returns_self(self):
        """Test compiled autograd function that returns self"""
        in_ref = torch.randn(4, device="{}:{}".format(self.backend, self.device_0), requires_grad=True)
        op = eval("torch.ops.{}.custom_autograd_fn_returns_self".format(self.backend))
        out_ref = op(in_ref)
        out_ref.sum().backward()

        in_test = in_ref.detach().clone().requires_grad_(True)
        # TODO(FFFrog): Need to support inductor first.
        out_test = torch.compile(backend="aot_eager")(op)(in_test)
        out_test.sum().backward()

        self.assertEqual(out_ref, out_test)
        self.assertEqual(in_ref.grad, in_test.grad)

    @skipIfTorchDynamo("Temporary disabled due to torch._ops.OpOverloadPacket")
    def test_compile_autograd_function_aliasing(self):
        """Test compiled autograd function with aliasing"""
        in_ref = torch.randn(4, device="{}:{}".format(self.backend, self.device_0), requires_grad=True)
        op = eval("torch.ops.{}.custom_autograd_fn_aliasing".format(self.backend))
        out_ref = op(in_ref)
        out_ref.sum().backward()

        in_test = in_ref.detach().clone().requires_grad_(True)
        # TODO(FFFrog): Need to support inductor first.
        out_test = torch.compile(backend="aot_eager")(op)(in_test)
        out_test.sum().backward()

        self.assertEqual(out_ref, out_test)
        self.assertEqual(in_ref.grad, in_test.grad)


class TestFallback(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    def test_scalar_type_fallback(self):
        """Test scalar type fallback to CPU"""
        x_cpu = torch.Tensor([[0, 0, 0, 1, 1, 2], [0, 1, 2, 1, 2, 2]]).to(torch.int64)
        x = torch.triu_indices(3, 3, device="{}:{}".format(self.backend, self.device_0))
        self.assertEqual(x_cpu, x)

    def test_tensor_type_fallback(self):
        """Test tensor type fallback to CPU"""
        x = torch.Tensor([[1, 2, 3], [2, 3, 4]]).to("{}:{}".format(self.backend, self.device_0))
        y = torch.Tensor([1, 0, 2]).to("{}:{}".format(self.backend, self.device_0))
        self.assertTrue(x.device.type, self.backend)
        self.assertFalse(x.is_cpu)

        z_cpu = torch.Tensor([[0, 2, 1], [1, 3, 2]])
        # call sub op, which will fallback to cpu
        z = torch.sub(x, y)
        self.assertEqual(z_cpu, z)

        # call index op, which will fallback to cpu
        z_cpu = torch.Tensor([3, 1])
        y = torch.Tensor([1, 0]).long().to("{}:{}".format(self.backend, self.device_0))
        z = x[y, y]
        self.assertEqual(z_cpu, z)

    def test_tensorlist_type_fallback(self):
        """Test tensor list type fallback to CPU"""
        # create tensors located in custom device
        v_device = torch.Tensor([1, 2, 3]).to("{}:{}".format(self.backend, self.device_0))
        # create result tensor located in cpu
        z_cpu = torch.Tensor([2, 4, 6])
        # create tensorlist for foreach_add op
        x = (v_device, v_device)
        y = (v_device, v_device)

        # Check that our device is correct.
        self.assertTrue(v_device.device.type == self.backend)
        self.assertFalse(v_device.is_cpu)

        # call _foreach_add op, which will fallback to cpu
        z = torch._foreach_add(x, y)
        self.assertEqual(z_cpu, z[0])
        self.assertEqual(z_cpu, z[1])


@unittest.skip("Skipping all fused attention tests")
class TestSDPA(NNTestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    @skipIfTorchDynamo()
    def test_fused_sdp_choice_privateuseone(self):
        """Test fused SDP choice for privateuse1 backend"""
        batch_size, seq_len, num_heads, head_dim = 4, 256, 2, 128
        make_tensor = functools.partial(torch.rand, device="cpu", dtype=torch.float16)
        shape = SDPAShape(batch_size, num_heads, seq_len, head_dim)
        q_cpu, k_cpu, v_cpu = make_tensor(shape), make_tensor(shape), make_tensor(shape)
        q_privateuse1 = q_cpu.to("{}:{}".format(self.backend, self.device_0))
        k_privateuse1 = k_cpu.to("{}:{}".format(self.backend, self.device_0))
        v_privateuse1 = v_cpu.to("{}:{}".format(self.backend, self.device_0))
        assert torch._fused_sdp_choice(q_privateuse1, k_privateuse1, v_privateuse1) == SDPBackend.OVERRIDEABLE.value

    def test_scaled_dot_product_fused_attention_overrideable(self):
        """Test scaled dot product fused attention overrideable forward"""
        batch_size, seq_len, num_heads, head_dim = 4, 256, 2, 128
        make_tensor = functools.partial(torch.rand, device="cpu", dtype=torch.float16)
        shape = SDPAShape(batch_size, num_heads, seq_len, head_dim)
        q_cpu, k_cpu, v_cpu = make_tensor(shape), make_tensor(shape), make_tensor(shape)
        q_privateuse1 = q_cpu.to("{}:{}".format(self.backend, self.device_0))
        k_privateuse1 = k_cpu.to("{}:{}".format(self.backend, self.device_0))
        v_privateuse1 = v_cpu.to("{}:{}".format(self.backend, self.device_0))
        torch.nn.functional.scaled_dot_product_attention(
            q_privateuse1, k_privateuse1, v_privateuse1, attn_mask=None, dropout_p=0.0
        )

    def test_scaled_dot_product_fused_attention_overrideable_backward(self):
        """Test scaled dot product fused attention overrideable backward"""
        batch_size, seq_len, num_heads, head_dim = 4, 256, 2, 128
        make_tensor = functools.partial(torch.rand, device="cpu", dtype=torch.float16, requires_grad=True)
        shape = (batch_size, num_heads, seq_len, head_dim)
        q_cpu, k_cpu, v_cpu = make_tensor(shape), make_tensor(shape), make_tensor(shape)
        attn_mask = make_tensor((batch_size, num_heads, seq_len, seq_len))
        q_privateuse1 = q_cpu.to("{}:{}".format(self.backend, self.device_0))
        k_privateuse1 = k_cpu.to("{}:{}".format(self.backend, self.device_0))
        v_privateuse1 = v_cpu.to("{}:{}".format(self.backend, self.device_0))
        attn_mask_privateuse1 = attn_mask.to("{}:{}".format(self.backend, self.device_0))
        (
            output,
            logsumexp,
            cum_seq_q,
            cum_seq_k,
            max_q,
            max_k,
            philox_seed,
            philox_offset,
            _debug_attn_mask,
        ) = torch.ops.aten._scaled_dot_product_fused_attention_overrideable(
            q_privateuse1, k_privateuse1, v_privateuse1, attn_bias=attn_mask_privateuse1
        )

        rand_upward = torch.rand(shape, device="cpu", dtype=torch.float16, requires_grad=False)
        rand_upward_privateuse1 = rand_upward.to(self.backend)
        grad_input_mask = [True, True, True, True]
        _grad_q, _grad_k, _grad_v, _grad_attn_mask = (
            torch.ops.aten._scaled_dot_product_fused_attention_overrideable_backward(
                rand_upward_privateuse1,
                q_privateuse1,
                k_privateuse1,
                v_privateuse1,
                attn_mask_privateuse1,
                grad_input_mask,
                output,
                logsumexp,
                cum_seq_q,
                cum_seq_k,
                max_q,
                max_k,
                dropout_p=0.0,
                is_causal=False,
                philox_seed=philox_seed,
                philox_offset=philox_offset,
            )
        )


class TestFactoryExtended(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    def test_empty_with_memory_format(self):
        """Test empty tensor creation with memory format"""
        x = torch.empty(
            1,
            2,
            3,
            4,
            device="{}:{}".format(self.backend, self.device_0),
            memory_format=torch.channels_last,
        )
        self.assertEqual(x.device.type, self.backend)
        self.assertEqual(x.shape, torch.Size([1, 2, 3, 4]))

        x = torch.empty(
            2,
            3,
            4,
            device="{}:{}".format(self.backend, self.device_0),
            memory_format=torch.contiguous_format,
        )
        self.assertEqual(x.device.type, self.backend)
        self.assertTrue(x.is_contiguous())

    def test_empty_strided(self):
        """Test empty_strided tensor creation"""
        size = (3, 4)
        stride = (4, 1)
        x = torch.empty_strided(size, stride, device="{}:{}".format(self.backend, self.device_0))
        self.assertEqual(x.device.type, self.backend)
        self.assertEqual(x.shape, torch.Size(size))
        self.assertEqual(x.stride(), stride)

    def test_ones(self):
        """Test ones tensor creation"""
        x = torch.ones(3, 4, device="{}:{}".format(self.backend, self.device_0))
        self.assertEqual(x.device.type, self.backend)
        self.assertEqual(x.shape, torch.Size([3, 4]))
        self.assertTrue(torch.all(x == 1))

    def test_ones_like(self):
        """Test ones_like tensor creation"""
        x = torch.randn(3, 4, device="{}:{}".format(self.backend, self.device_0))
        y = torch.ones_like(x)
        self.assertEqual(y.device.type, self.backend)
        self.assertEqual(y.shape, x.shape)
        self.assertTrue(torch.all(y == 1))

    def test_randn(self):
        """Test randn tensor creation"""
        x = torch.randn(3, 4, device="{}:{}".format(self.backend, self.device_0))
        self.assertEqual(x.device.type, self.backend)
        self.assertEqual(x.shape, torch.Size([3, 4]))

    def test_full(self):
        """Test full tensor creation"""
        x = torch.full((3, 4), 5.0, device="{}:{}".format(self.backend, self.device_0))
        self.assertEqual(x.device.type, self.backend)
        self.assertEqual(x.shape, torch.Size([3, 4]))
        self.assertTrue(torch.all(x == 5.0))


class TestCopyExtended(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    def test_copy_different_dtypes(self):
        """Test copy with different dtypes"""
        x = torch.randn(
            3,
            4,
            dtype=torch.float32,
            device="{}:{}".format(self.backend, self.device_0),
        )
        y = torch.empty(
            3,
            4,
            dtype=torch.float64,
            device="{}:{}".format(self.backend, self.device_0),
        )
        y.copy_(x)
        self.assertEqual(y.dtype, torch.float64)
        self.assertEqual(y.cpu(), x.cpu().double())

    def test_clone(self):
        """Test tensor clone"""
        x = torch.randn(3, 4, device="{}:{}".format(self.backend, self.device_0))
        y = x.clone()
        self.assertEqual(y.device.type, self.backend)
        self.assertEqual(y, x)
        self.assertNotEqual(y.data_ptr(), x.data_ptr())

    def test_copy_non_blocking(self):
        """Test non-blocking copy"""
        x = torch.randn(3, 4, device="{}:{}".format(self.backend, self.device_0))
        y = torch.empty(3, 4, device="{}:{}".format(self.backend, self.device_0))
        y.copy_(x, non_blocking=True)
        self.assertEqual(y, x)


class TestOpsExtended(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    def test_view(self):
        """Test tensor view operation"""
        x = torch.randn(2, 3, 4, device="{}:{}".format(self.backend, self.device_0))
        y = x.view(6, 4)
        self.assertEqual(y.device.type, self.backend)
        self.assertEqual(y.shape, torch.Size([6, 4]))
        self.assertEqual(x.data_ptr(), y.data_ptr())

    def test_reshape(self):
        """Test tensor reshape operation"""
        x = torch.randn(2, 3, 4, device="{}:{}".format(self.backend, self.device_0))
        y = x.reshape(6, 4)
        self.assertEqual(y.device.type, self.backend)
        self.assertEqual(y.shape, torch.Size([6, 4]))

    def test_as_strided(self):
        """Test as_strided operation"""
        x = torch.randn(3, 4, device="{}:{}".format(self.backend, self.device_0))
        y = torch.as_strided(x, (2, 2), (4, 1), 1)
        self.assertEqual(y.device.type, self.backend)
        self.assertEqual(y.shape, torch.Size([2, 2]))

    def test_local_scalar_dense(self):
        """Test local scalar dense extraction"""
        x = torch.tensor([5.0], device="{}:{}".format(self.backend, self.device_0))
        scalar = x.item()
        self.assertEqual(scalar, 5.0)

    def test_set_tensor(self):
        """Test set_ operation with tensor source"""
        x = torch.randn(3, 4, device="{}:{}".format(self.backend, self.device_0))
        y = torch.empty(3, 4, device="{}:{}".format(self.backend, self.device_0))
        y.set_(x)
        self.assertEqual(y, x)

    def test_set_storage(self):
        """Test set_ operation with storage source"""
        x = torch.randn(3, 4, device="{}:{}".format(self.backend, self.device_0))
        storage = x.storage()
        y = torch.empty(3, 4, device="{}:{}".format(self.backend, self.device_0))
        y.set_(storage, 0, y.size())
        self.assertEqual(y, x)


class TestSTUBExtended(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    @unittest.skip("Skipping abs stub test, not registering abs stub anymore")
    def test_abs_contiguous(self):
        """Test abs operation with contiguous tensor"""
        x = torch.randn(
            2,
            3,
            dtype=torch.float32,
            device="{}:{}".format(self.backend, self.device_0),
        )
        y = torch.abs(x)
        self.assertEqual(y.device.type, self.backend)
        self.assertTrue(torch.all(y >= 0))
        self.assertEqual(y.shape, x.shape)

    @unittest.skip("Skipping abs stub test, not registering abs stub anymore")
    def test_abs_non_contiguous(self):
        """Test abs operation with non-contiguous tensor"""
        x = torch.randn(
            2,
            3,
            dtype=torch.float32,
            device="{}:{}".format(self.backend, self.device_0),
        )
        x_t = x.t()  # Transpose makes it non-contiguous
        y = torch.abs(x_t)
        self.assertEqual(y.device.type, self.backend)
        self.assertTrue(torch.all(y >= 0))

    @unittest.skip("Skipping abs stub test, not registering abs stub anymore")
    def test_custom_abs(self):
        """Test custom abs operation"""
        x = torch.randn(
            2,
            3,
            dtype=torch.float32,
            device="{}:{}".format(self.backend, self.device_0),
        )
        y = eval("torch.ops.{}.custom_abs(x)".format(self.backend))
        self.assertEqual(y.device.type, self.backend)
        self.assertTrue(torch.all(y >= 0))
        self.assertEqual(y.shape, x.shape)

    @unittest.skip("Skipping abs stub test, not registering abs stub anymore")
    def test_abs_out(self):
        """Test abs with output tensor"""
        x = torch.randn(
            2,
            3,
            dtype=torch.float32,
            device="{}:{}".format(self.backend, self.device_0),
        )
        out = torch.empty_like(x)
        torch.abs(x, out=out)
        self.assertEqual(out.device.type, self.backend)
        self.assertTrue(torch.all(out >= 0))
        self.assertEqual(out, torch.abs(x))


@unittest.skip("Skipping all quantization tests")
class TestQuantizationExtended(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    def test_quantize_per_tensor_different_scales(self):
        """Test quantization with different scales"""
        x = torch.randn(
            3,
            4,
            5,
            dtype=torch.float32,
            device="{}:{}".format(self.backend, self.device_0),
        )

        scale = 0.1
        zero_point = 10
        quantized = torch.quantize_per_tensor(x, scale, zero_point, torch.qint8)
        self.assertEqual(quantized.device.type, self.backend)
        self.assertEqual(quantized.dtype, torch.qint8)
        self.assertEqual(quantized.q_scale(), scale)
        self.assertEqual(quantized.q_zero_point(), zero_point)

    def test_quantize_per_tensor_quint8(self):
        """Test quantization with quint8 dtype"""
        x = torch.randn(
            3,
            4,
            dtype=torch.float32,
            device="{}:{}".format(self.backend, self.device_0),
        )
        quantized = torch.quantize_per_tensor(x, 0.1, 128, torch.quint8)
        self.assertEqual(quantized.device.type, self.backend)
        self.assertEqual(quantized.dtype, torch.quint8)

    def test_dequantize(self):
        """Test dequantization"""
        x = torch.randn(
            3,
            4,
            dtype=torch.float32,
            device="{}:{}".format(self.backend, self.device_0),
        )
        quantized = torch.quantize_per_tensor(x, 0.1, 10, torch.qint8)
        dequantized = quantized.dequantize()
        self.assertEqual(dequantized.device.type, self.backend)
        self.assertEqual(dequantized.dtype, torch.float32)


class TestFallbackExtended(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    @unittest.skip("Skipping blocklist test, removed abs block")
    def test_cpu_fallback_blocklist(self):
        """Test that abs is blocked from CPU fallback"""
        x = torch.randn(
            2,
            3,
            dtype=torch.float32,
            device="{}:{}".format(self.backend, self.device_0),
        )
        # abs should work (it's implemented)
        y = torch.abs(x)
        self.assertEqual(y.device.type, self.backend)

        # But abs.out should also work
        out = torch.empty_like(x)
        torch.abs(x, out=out)
        self.assertEqual(out.device.type, self.backend)

    def test_fallback_operations(self):
        """Test various fallback operations"""
        x = torch.randn(3, 4, device="{}:{}".format(self.backend, self.device_0))
        y = torch.randn(3, 4, device="{}:{}".format(self.backend, self.device_0))

        # Operations that should fallback to CPU
        z = torch.add(x, y)
        self.assertEqual(z.device.type, self.backend)

        z = torch.mul(x, y)
        self.assertEqual(z.device.type, self.backend)

    def test_fallback_with_scalars(self):
        """Test fallback with scalar operations"""
        x = torch.randn(3, 4, device="{}:{}".format(self.backend, self.device_0))
        y = x + 1.0
        self.assertEqual(y.device.type, self.backend)

        y = x * 2.0
        self.assertEqual(y.device.type, self.backend)

        y = 1 - x
        self.assertEqual(y.device.type, self.backend)


@unittest.skip("Skipping all attention tests")
class TestSDPAExtended(NNTestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    @skipIfTorchDynamo()
    def test_fused_sdp_choice_with_mask(self):
        """Test fused SDP choice with attention mask"""
        batch_size, seq_len, num_heads, head_dim = 4, 256, 2, 128
        make_tensor = functools.partial(torch.rand, device="cpu", dtype=torch.float16)
        shape = SDPAShape(batch_size, num_heads, seq_len, head_dim)
        q_cpu, k_cpu, v_cpu = make_tensor(shape), make_tensor(shape), make_tensor(shape)
        attn_mask = make_tensor((batch_size, num_heads, seq_len, seq_len))

        q_privateuse1 = q_cpu.to("{}:{}".format(self.backend, self.device_0))
        k_privateuse1 = k_cpu.to("{}:{}".format(self.backend, self.device_0))
        v_privateuse1 = v_cpu.to("{}:{}".format(self.backend, self.device_0))
        attn_mask_privateuse1 = attn_mask.to("{}:{}".format(self.backend, self.device_0))

        backend = torch._fused_sdp_choice(q_privateuse1, k_privateuse1, v_privateuse1, attn_mask_privateuse1)
        self.assertEqual(backend, SDPBackend.OVERRIDEABLE.value)

    @skipIfTorchDynamo()
    def test_scaled_dot_product_attention_with_dropout(self):
        """Test scaled dot product attention with dropout"""
        batch_size, seq_len, num_heads, head_dim = 4, 256, 2, 128
        make_tensor = functools.partial(torch.rand, device="cpu", dtype=torch.float16)
        shape = SDPAShape(batch_size, num_heads, seq_len, head_dim)
        q_cpu, k_cpu, v_cpu = make_tensor(shape), make_tensor(shape), make_tensor(shape)

        q_privateuse1 = q_cpu.to("{}:{}".format(self.backend, self.device_0))
        k_privateuse1 = k_cpu.to("{}:{}".format(self.backend, self.device_0))
        v_privateuse1 = v_cpu.to("{}:{}".format(self.backend, self.device_0))

        output = torch.nn.functional.scaled_dot_product_attention(
            q_privateuse1,
            k_privateuse1,
            v_privateuse1,
            attn_mask=None,
            dropout_p=0.1,
            is_causal=False,
        )
        self.assertEqual(output.device.type, self.backend)
        self.assertEqual(output.shape, shape)

    @skipIfTorchDynamo()
    def test_scaled_dot_product_attention_is_causal(self):
        """Test scaled dot product attention with causal mask"""
        batch_size, seq_len, num_heads, head_dim = 4, 256, 2, 128
        make_tensor = functools.partial(torch.rand, device="cpu", dtype=torch.float16)
        shape = SDPAShape(batch_size, num_heads, seq_len, head_dim)
        q_cpu, k_cpu, v_cpu = make_tensor(shape), make_tensor(shape), make_tensor(shape)

        q_privateuse1 = q_cpu.to("{}:{}".format(self.backend, self.device_0))
        k_privateuse1 = k_cpu.to("{}:{}".format(self.backend, self.device_0))
        v_privateuse1 = v_cpu.to("{}:{}".format(self.backend, self.device_0))

        output = torch.nn.functional.scaled_dot_product_attention(
            q_privateuse1,
            k_privateuse1,
            v_privateuse1,
            attn_mask=None,
            dropout_p=0.0,
            is_causal=True,
        )
        self.assertEqual(output.device.type, self.backend)
        self.assertEqual(output.shape, shape)


@unittest.skip("Skipping all Autograd tests")
class TestCustomAutogradFunctions(TestCase):
    # class scope test settings for switching backend easily
    # example: "spel", "cuda", "cpu", etc.
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_openreg backend from the mapping
    openreg_devices = [idx for idx, name in backend_mapping.items() if name == "spel_openreg"]
    device_0 = openreg_devices[0] if len(openreg_devices) > 0 else None
    device_1 = openreg_devices[1] if len(openreg_devices) > 1 else None

    def test_custom_autograd_fn_returns_self_basic(self):
        """Test basic usage of custom_autograd_fn_returns_self"""
        x = torch.randn(4, device="{}:{}".format(self.backend, self.device_0), requires_grad=True)
        y = eval("torch.ops.{}.custom_autograd_fn_returns_self(x)".format(self.backend))

        # Should return the same tensor
        self.assertEqual(x, y)
        self.assertTrue(y.requires_grad)

        # Test backward
        loss = y.sum()
        loss.backward()
        self.assertIsNotNone(x.grad)
        # Gradient should be 0.5 * 1.0 = 0.5
        self.assertTrue(torch.allclose(x.grad, torch.ones_like(x) * 0.5))

    def test_custom_autograd_fn_aliasing_basic(self):
        """Test basic usage of custom_autograd_fn_aliasing"""
        x = torch.randn(4, device="{}:{}".format(self.backend, self.device_0), requires_grad=True)
        y = eval("torch.ops.{}.custom_autograd_fn_aliasing(x)".format(self.backend))

        # Should return a view of the same tensor
        self.assertEqual(x.shape, y.shape)
        self.assertTrue(y.requires_grad)

        # Test backward
        loss = y.sum()
        loss.backward()
        self.assertIsNotNone(x.grad)
        # Gradient should be 0.5 * 1.0 = 0.5
        self.assertTrue(torch.allclose(x.grad, torch.ones_like(x) * 0.5))

    def test_custom_autograd_fn_returns_self_no_grad(self):
        """Test custom_autograd_fn_returns_self without requires_grad"""
        x = torch.randn(4, device="{}:{}".format(self.backend, self.device_0), requires_grad=False)
        y = eval("torch.ops.{}.custom_autograd_fn_returns_self(x)".format(self.backend))
        self.assertEqual(x, y)
        self.assertFalse(y.requires_grad)

    def test_custom_autograd_fn_aliasing_no_grad(self):
        """Test custom_autograd_fn_aliasing without requires_grad"""
        x = torch.randn(4, device="{}:{}".format(self.backend, self.device_0), requires_grad=False)
        y = eval("torch.ops.{}.custom_autograd_fn_aliasing(x)".format(self.backend))
        self.assertEqual(x.shape, y.shape)
        self.assertFalse(y.requires_grad)


class TestComputeOps(TestCase):
    backend = "spel"
    backend_mapping = torch.spel.get_backend_mapping()

    # Get device indices for spel_cmmdc_sim backend from the mapping
    cmmdc_sim_devices = [idx for idx, name in backend_mapping.items() if name == "spel_cmmdc_sim"]
    device_0 = cmmdc_sim_devices[0] if len(cmmdc_sim_devices) > 0 else None

    def test_mm_out(self):
        """Test mm.out with device, shape, and dtype checks"""
        torch.manual_seed(1337)
        x = torch.randn(2, 3, dtype=torch.float32, device=self.device_0)
        y = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        out = torch.empty(2, 4, dtype=torch.float32, device=self.device_0)

        # Matmul is composite, 2d matmul will come to aten::mm.out
        torch.matmul(x, y, out=out)

        # Verify output tensor is on the correct spel device
        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.device.index, self.device_0)

        # Verify output shape is correct (MxK @ KxN = MxN)
        self.assertEqual(out.shape, torch.Size([2, 4]))

        # Verify dtype is preserved
        self.assertEqual(out.dtype, torch.float32)

        # Verify result
        x_cpu = x.cpu()
        y_cpu = y.cpu()
        out_cpu = out.cpu()

        torch.matmul(x_cpu, y_cpu, out=out_cpu)
        torch.testing.assert_close(out.cpu(), out_cpu)

    def test_mm_out_dtypes(self):
        """Test mm.out with unsupported dtype, should fallback to cpu and work"""
        torch.manual_seed(1337)
        x = torch.randn(2, 3, dtype=torch.float16, device=self.device_0)
        y = torch.randn(3, 4, dtype=torch.float16, device=self.device_0)
        out = torch.empty(2, 4, dtype=torch.float16, device=self.device_0)

        # Matmul is composite, 2d matmul will come to aten::mm.out
        torch.matmul(x, y, out=out)

        # Verify output tensor is on the correct spel device
        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.device.index, self.device_0)

        # Verify output shape is correct (MxK @ KxN = MxN)
        self.assertEqual(out.shape, torch.Size([2, 4]))

        # Verify dtype is preserved, through cpu fallback
        self.assertEqual(out.dtype, torch.float16)

    def test_mm_out_bfloat16(self):
        """Test mm.out with bfloat16 dtype, should fallback to cpu"""
        torch.manual_seed(1337)
        x = torch.randn(2, 3, dtype=torch.bfloat16, device=self.device_0)
        y = torch.randn(3, 4, dtype=torch.bfloat16, device=self.device_0)
        out = torch.empty(2, 4, dtype=torch.bfloat16, device=self.device_0)

        torch.matmul(x, y, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.device.index, self.device_0)
        self.assertEqual(out.shape, torch.Size([2, 4]))
        self.assertEqual(out.dtype, torch.bfloat16)

    def test_mm_out_float64(self):
        """Test mm.out with float64 dtype, should fallback to cpu"""
        torch.manual_seed(1337)
        x = torch.randn(2, 3, dtype=torch.float64, device=self.device_0)
        y = torch.randn(3, 4, dtype=torch.float64, device=self.device_0)
        out = torch.empty(2, 4, dtype=torch.float64, device=self.device_0)

        torch.matmul(x, y, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.device.index, self.device_0)
        self.assertEqual(out.shape, torch.Size([2, 4]))
        self.assertEqual(out.dtype, torch.float64)

    def test_mm_out_uint8(self):
        """Test mm.out with uint8 dtype, should fallback to cpu"""
        x = torch.randint(0, 10, (2, 3), dtype=torch.uint8, device=self.device_0)
        y = torch.randint(0, 10, (3, 4), dtype=torch.uint8, device=self.device_0)
        out = torch.empty(2, 4, dtype=torch.uint8, device=self.device_0)

        torch.matmul(x, y, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.device.index, self.device_0)
        self.assertEqual(out.shape, torch.Size([2, 4]))
        self.assertEqual(out.dtype, torch.uint8)

    def test_mm_out_int8(self):
        """Test mm.out with int8 dtype, should fallback to cpu"""
        x = torch.randint(-10, 10, (2, 3), dtype=torch.int8, device=self.device_0)
        y = torch.randint(-10, 10, (3, 4), dtype=torch.int8, device=self.device_0)
        out = torch.empty(2, 4, dtype=torch.int8, device=self.device_0)

        torch.matmul(x, y, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.device.index, self.device_0)
        self.assertEqual(out.shape, torch.Size([2, 4]))
        self.assertEqual(out.dtype, torch.int8)

    def test_mm_out_int16(self):
        """Test mm.out with int16 dtype, should fallback to cpu"""
        x = torch.randint(-100, 100, (2, 3), dtype=torch.int16, device=self.device_0)
        y = torch.randint(-100, 100, (3, 4), dtype=torch.int16, device=self.device_0)
        out = torch.empty(2, 4, dtype=torch.int16, device=self.device_0)

        torch.matmul(x, y, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.device.index, self.device_0)
        self.assertEqual(out.shape, torch.Size([2, 4]))
        self.assertEqual(out.dtype, torch.int16)

    def test_mm_out_int32(self):
        """Test mm.out with int32 dtype, should fallback to cpu"""
        x = torch.randint(-1000, 1000, (2, 3), dtype=torch.int32, device=self.device_0)
        y = torch.randint(-1000, 1000, (3, 4), dtype=torch.int32, device=self.device_0)
        out = torch.empty(2, 4, dtype=torch.int32, device=self.device_0)

        torch.matmul(x, y, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.device.index, self.device_0)
        self.assertEqual(out.shape, torch.Size([2, 4]))
        self.assertEqual(out.dtype, torch.int32)

    def test_mm_out_int64(self):
        """Test mm.out with int64 dtype, should fallback to cpu"""
        x = torch.randint(-10000, 10000, (2, 3), dtype=torch.int64, device=self.device_0)
        y = torch.randint(-10000, 10000, (3, 4), dtype=torch.int64, device=self.device_0)
        out = torch.empty(2, 4, dtype=torch.int64, device=self.device_0)

        torch.matmul(x, y, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.device.index, self.device_0)
        self.assertEqual(out.shape, torch.Size([2, 4]))
        self.assertEqual(out.dtype, torch.int64)

    def test_mm_out_square_matrices(self):
        """Test mm.out with square matrix multiplication"""
        torch.manual_seed(1337)

        x = torch.randn(5, 5, dtype=torch.float32, device=self.device_0)
        y = torch.randn(5, 5, dtype=torch.float32, device=self.device_0)
        out = torch.empty(5, 5, dtype=torch.float32, device=self.device_0)

        torch.matmul(x, y, out=out)

        self.assertEqual(out.shape, torch.Size([5, 5]))
        self.assertEqual(out.dtype, torch.float32)
        self.assertEqual(out.device.type, self.backend)

    def test_mm_out_large_matrices(self):
        """Test mm.out with larger matrices"""
        torch.manual_seed(1337)

        x = torch.randn(64, 128, dtype=torch.float32, device=self.device_0)
        y = torch.randn(128, 256, dtype=torch.float32, device=self.device_0)
        out = torch.empty(64, 256, dtype=torch.float32, device=self.device_0)

        torch.matmul(x, y, out=out)

        self.assertEqual(out.shape, torch.Size([64, 256]))
        self.assertEqual(out.dtype, torch.float32)
        self.assertEqual(out.device.type, self.backend)

    def test_matmul_out(self):
        """Test matmul.out (2D) with device, shape, and dtype checks"""
        torch.manual_seed(1337)
        x = torch.randn(2, 3, dtype=torch.float32, device=self.device_0)
        y = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        out = torch.empty(2, 4, dtype=torch.float32, device=self.device_0)

        # 2D matmul dispatches to matmul.out (which reuses mm.out)
        torch.matmul(x, y, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.device.index, self.device_0)
        self.assertEqual(out.shape, torch.Size([2, 4]))
        self.assertEqual(out.dtype, torch.float32)

        # Verify result
        x_cpu = x.cpu()
        y_cpu = y.cpu()
        out_cpu = out.cpu()
        torch.matmul(x_cpu, y_cpu, out=out_cpu)
        torch.testing.assert_close(out.cpu(), out_cpu)

    def test_mul_out(self):
        """Test mul.out with device, shape, and dtype checks"""
        torch.manual_seed(1337)
        x = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        y = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        out = torch.empty(3, 4, dtype=torch.float32, device=self.device_0)

        torch.mul(x, y, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.device.index, self.device_0)
        self.assertEqual(out.shape, torch.Size([3, 4]))
        self.assertEqual(out.dtype, torch.float32)

        # Verify result
        x_cpu = x.cpu()
        y_cpu = y.cpu()
        out_cpu = out.cpu()
        torch.mul(x_cpu, y_cpu, out=out_cpu)
        torch.testing.assert_close(out.cpu(), out_cpu)

    def test_mul_out_broadcast(self):
        """Test mul.out with broadcasting"""
        torch.manual_seed(1337)
        x = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        y = torch.randn(4, dtype=torch.float32, device=self.device_0)
        out = torch.empty(3, 4, dtype=torch.float32, device=self.device_0)

        torch.mul(x, y, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.shape, torch.Size([3, 4]))

        # Verify result
        x_cpu = x.cpu()
        y_cpu = y.cpu()
        out_cpu = out.cpu()
        torch.mul(x_cpu, y_cpu, out=out_cpu)
        torch.testing.assert_close(out.cpu(), out_cpu)

    def test_mean_dim_out(self):
        """Test mean.dim_out with device, shape, and dtype checks"""
        torch.manual_seed(1337)
        x = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        out = torch.empty(4, dtype=torch.float32, device=self.device_0)

        # mean along dim 0
        torch.mean(x, dim=0, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.device.index, self.device_0)
        self.assertEqual(out.shape, torch.Size([4]))
        self.assertEqual(out.dtype, torch.float32)

        # Verify result
        x_cpu = x.cpu()
        out_cpu = out.cpu()
        torch.mean(x_cpu, dim=0, out=out_cpu)
        torch.testing.assert_close(out.cpu(), out_cpu)

    def test_mean_dim_out_keepdim(self):
        """Test mean.dim_out with keepdim=True"""
        torch.manual_seed(1337)
        x = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        out = torch.empty(1, 4, dtype=torch.float32, device=self.device_0)

        torch.mean(x, dim=0, keepdim=True, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.shape, torch.Size([1, 4]))

        # Verify result
        x_cpu = x.cpu()
        out_cpu = out.cpu()
        torch.mean(x_cpu, dim=0, keepdim=True, out=out_cpu)
        torch.testing.assert_close(out.cpu(), out_cpu)

    def test_mean_dim_out_all_dims(self):
        """Test mean.dim_out over all dimensions"""
        torch.manual_seed(1337)
        x = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        out = torch.empty((), dtype=torch.float32, device=self.device_0)

        # mean over all dims (empty dim list)
        torch.mean(x, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.shape, torch.Size([]))

        # Verify result
        x_cpu = x.cpu()
        out_cpu = out.cpu()
        torch.mean(x_cpu, out=out_cpu)
        torch.testing.assert_close(out.cpu(), out_cpu)

    def test_cat_out(self):
        """Test cat.out with device, shape, and dtype checks"""
        torch.manual_seed(1337)
        x = torch.randn(2, 4, dtype=torch.float32, device=self.device_0)
        y = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        out = torch.empty(5, 4, dtype=torch.float32, device=self.device_0)

        torch.cat([x, y], dim=0, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.device.index, self.device_0)
        self.assertEqual(out.shape, torch.Size([5, 4]))
        self.assertEqual(out.dtype, torch.float32)

        # Verify result
        x_cpu = x.cpu()
        y_cpu = y.cpu()
        out_cpu = out.cpu()
        torch.cat([x_cpu, y_cpu], dim=0, out=out_cpu)
        torch.testing.assert_close(out.cpu(), out_cpu)

    def test_cat_out_dim1(self):
        """Test cat.out along dim 1"""
        torch.manual_seed(1337)
        x = torch.randn(4, 2, dtype=torch.float32, device=self.device_0)
        y = torch.randn(4, 3, dtype=torch.float32, device=self.device_0)
        out = torch.empty(4, 5, dtype=torch.float32, device=self.device_0)

        torch.cat([x, y], dim=1, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.shape, torch.Size([4, 5]))

        # Verify result
        x_cpu = x.cpu()
        y_cpu = y.cpu()
        out_cpu = out.cpu()
        torch.cat([x_cpu, y_cpu], dim=1, out=out_cpu)
        torch.testing.assert_close(out.cpu(), out_cpu)

    def test_cat_out_three_tensors(self):
        """Test cat.out with three tensors"""
        torch.manual_seed(1337)
        x = torch.randn(2, 4, dtype=torch.float32, device=self.device_0)
        y = torch.randn(2, 4, dtype=torch.float32, device=self.device_0)
        z = torch.randn(2, 4, dtype=torch.float32, device=self.device_0)
        out = torch.empty(6, 4, dtype=torch.float32, device=self.device_0)

        torch.cat([x, y, z], dim=0, out=out)

        self.assertEqual(out.device.type, self.backend)
        self.assertEqual(out.shape, torch.Size([6, 4]))

        # Verify result
        x_cpu = x.cpu()
        y_cpu = y.cpu()
        z_cpu = z.cpu()
        out_cpu = out.cpu()
        torch.cat([x_cpu, y_cpu, z_cpu], dim=0, out=out_cpu)
        torch.testing.assert_close(out.cpu(), out_cpu)

    def test_div__tensor(self):
        """Test div_.tensor (in-place division) with device and dtype checks"""
        torch.manual_seed(1337)
        x = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        y = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)

        # Store original x for comparison
        x_original = x.clone().cpu()
        y_cpu = y.cpu()

        # In-place division
        x.div_(y)

        self.assertEqual(x.device.type, self.backend)
        self.assertEqual(x.device.index, self.device_0)
        self.assertEqual(x.shape, torch.Size([3, 4]))
        self.assertEqual(x.dtype, torch.float32)

        # Verify result: x / y
        expected = x_original / y_cpu
        torch.testing.assert_close(x.cpu(), expected)

    def test_div__tensor_broadcast(self):
        """Test div_.tensor with broadcasting"""
        torch.manual_seed(1337)
        x = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        y = torch.randn(4, dtype=torch.float32, device=self.device_0)

        x_original = x.clone().cpu()
        y_cpu = y.cpu()

        x.div_(y)

        self.assertEqual(x.device.type, self.backend)
        self.assertEqual(x.shape, torch.Size([3, 4]))

        expected = x_original / y_cpu
        torch.testing.assert_close(x.cpu(), expected)

    def test_div__scalar(self):
        """Test div_.scalar with a Python scalar"""
        torch.manual_seed(1337)
        x = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        x_original = x.clone().cpu()
        scalar = 2.0

        x.div_(scalar)

        self.assertEqual(x.device.type, self.backend)
        self.assertEqual(x.device.index, self.device_0)
        self.assertEqual(x.shape, torch.Size([3, 4]))

        expected = x_original / scalar
        torch.testing.assert_close(x.cpu(), expected)

    def test_div__scalar_int(self):
        """Test div_.scalar with an integer scalar"""
        torch.manual_seed(1337)
        x = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        x_original = x.clone().cpu()
        scalar = 4

        x.div_(scalar)

        self.assertEqual(x.device.type, self.backend)
        self.assertEqual(x.shape, torch.Size([3, 4]))

        expected = x_original / scalar
        torch.testing.assert_close(x.cpu(), expected)

    def test_div__tensor_0dim_cpu(self):
        """Test div_.tensor with a 0-dim CPU tensor"""
        torch.manual_seed(1337)
        x = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        scalar_tensor = torch.tensor(2.5)  # 0-dim CPU tensor
        x_original = x.clone().cpu()

        x.div_(scalar_tensor)

        self.assertEqual(x.device.type, self.backend)
        self.assertEqual(x.device.index, self.device_0)
        self.assertEqual(x.shape, torch.Size([3, 4]))

        expected = x_original / scalar_tensor.item()
        torch.testing.assert_close(x.cpu(), expected)

    def test_div__tensor_0dim_spel(self):
        """Test div_.tensor with a 0-dim spel tensor"""
        torch.manual_seed(1337)
        x = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        scalar_tensor = torch.tensor(2.5, device=self.device_0)  # 0-dim spel tensor
        x_original = x.clone().cpu()
        scalar_cpu = scalar_tensor.cpu()

        x.div_(scalar_tensor)

        self.assertEqual(x.device.type, self.backend)
        self.assertEqual(x.device.index, self.device_0)
        self.assertEqual(x.shape, torch.Size([3, 4]))

        expected = x_original / scalar_cpu
        torch.testing.assert_close(x.cpu(), expected)

    def test_div__tensor_nonzero_dim_cpu_fails(self):
        """Test that div_.tensor with non-0-dim CPU tensor raises error"""
        x = torch.randn(3, 4, dtype=torch.float32, device=self.device_0)
        cpu_tensor = torch.randn(2, 3)  # non-0-dim CPU tensor

        with self.assertRaises(RuntimeError):
            x.div_(cpu_tensor)

    def test_div__tensor_different_device_fails(self):
        """Test that div_.tensor with different spel device raises error"""
        # Get a different spel device if available
        backend_mapping = torch.spel.get_backend_mapping()
        other_devices = [idx for idx in backend_mapping.keys() if idx != self.device_0]

        if other_devices:
            other_device = other_devices[0]
            x = torch.randn(3, 4, dtype=torch.float32, device=f"spel:{self.device_0}")
            y = torch.randn(3, 4, dtype=torch.float32, device=f"spel:{other_device}")

            with self.assertRaises(RuntimeError):
                x.div_(y)
        else:
            # Skip if no other device available
            self.skipTest("No other spel device available for testing")


if __name__ == "__main__":
    run_tests()
