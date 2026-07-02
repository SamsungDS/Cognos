# CMMDC Hardware Backend for SPEL

## Table of Contents

1. [Overview](#1-overview)
2. [Prerequisites](#2-prerequisites)
3. [Build](#3-build)
4. [Hardware Setup](#4-hardware-setup)
5. [Run](#5-run)
6. [Hardware Dependencies Setup](#6-hardware-dependencies-setup)

---

## 1. Overview

`cmmdc_hw` is a hardware backend implementation for the Samsung PyTorch Extension Library (SPEL) framework. This backend provides integration with CXL-based hardware accelerators through the NDC API, enabling efficient computation and memory access on specialized hardware.

## 2. Prerequisites

### System Requirements

At least one host device and the CMMDC memory device (MRVL device with Linux OS) are needed in the system. For simplicity, the host also serves as the build machine and the screen for showing the device console.

- Ubuntu 24.04 as the host OS
- PCIe connection between host and device
- Serial port connection between host and device
- CXL-enabled Linux kernel on the host

### Dependencies

- CMake 3.18 or higher
- ARM64 cross-compiler (`aarch64-linux-gnu-gcc`)
- ARM Compute Library
- NDC API library (located at the NDC submodule by default)
- The vendor-specific device management library (iliad_core_mgmt)
- The kernel module for PNM device
- Device OS Image

## 3. Build

### Build the Backend Library with SPEL

Clone the NDC-API repo into this directory (third_party/cmmdc_hw). You can get it from `http://github.com/opencomputeproject/samsung-ndc`

First build the NDC code:

```bash
cmake .. -DNDC_TYPE=MRVL -DREGION_SRC=IOMEM -DCOMPUTELIBRARY_PATH=/path/to/ComputeLibrary && make -j
```

Then under the spel repo, run:

```bash
./scripts/build.sh -w
```

This should compile both the kernels and SPEL.

### Release Wheel Packaging

A release wheel built with `./scripts/build.sh -r -w` is self-contained: it bundles
`libndc.so` (the pre-built NDC host library) and the ARM kernel binaries alongside
`libcmmdc_hw.so`. The precondition is unchanged — the NDC API must be cloned and built at
`third_party/cmmdc_hw/ndc-api/build/` before running the wheel build; if `libndc.so` is
missing the install step fails loudly.

After `pip install`, the backend resolves `libndc.so` via its `$ORIGIN` rpath and locates the
kernel binaries (installed to `torch_spel/lib/cmmdc_kernels/`) relative to its own `.so`, so no
manual copying or environment variables are required for artifact discovery. The runtime region
config `/etc/ndc.conf` is *not* bundled and must still be created per machine (see
[Hardware Dependencies Setup](#6-hardware-dependencies-setup)).

### Kernel Binary Loading

The backend automatically loads kernel binaries from the kernels directory. Kernels must:

1. Be compiled as static executables
2. End with the auto-discovery keyword suffix (currently `_main`) (e.g., `gemm_main`)
3. Be located in the kernels directory

### Performance Optimizations

The kernel is optimized for ARM64 Neoverse-V2 processors with:

- OpenMP parallelization
- Fast math optimizations
- Cache-line aligned memory access (64-byte cache lines)
- 2MB memory alignment

## 4. Hardware Setup

Assuming all dependencies are ready, perform the steps below before a clean application run. To gather all hardware-related dependencies on the host (it is a one-time effort), refer to the instructions [here](#hardware-dependencies-setup) or the doc "How to use StructeraA.pdf" from NDS team.

1. Make sure `CXL_REGION` and `CXL_MEM_RAW_COMMANDS` are enabled on the host Linux kernel.

2. Use the host-side device management API to reset memory and reboot the device with OS image:
   ```bash
   ./iliad_core_mgmt -m mem0 -r
   ./iliad_core_mgmt -m mem0 -l ./Image -D dax12.0
   ```

3. Connect the separate device console via minicom:
   ```bash
   minicom -D /dev/ttyUSB0 -b 115200
   ```

4. Inside the device console (via minicom), initialize NDC registers:
   ```bash
   /opt # ./ndc_reg_init
   ```

   Then, reboot the host

5. Load the PNM kernel module:
   ```bash
   insmod pnm.ko
   ```

6. Reconfigure the memory device to be DAX mode:
   ```bash
   sudo daxctl reconfigure-device -m devdax all -f
   # Expected output:
   # [
   #   {
   #     "chardev":"dax12.0",
   #     "size":34359738368,
   #     "target_node":2,
   #     "align":2097152,
   #     "mode":"devdax"
   #   }
   # ]
   # reconfigured 1 device
   ```

7. Inside the device console (via minicom), launch the process for device management:
   ```bash
   /opt # ./ndc_dev_mgmt
   # example output
   # dir: /devmgmt/0/.
   # dir: /devmgmt/1/.
   # dir: /devmgmt/2/.
   # dir: /devmgmt/3/.
   # *** All kernel slot paths are initialized  ***
   # *** All NDC Registers are mapped ***
   # Start CPU total util
   # [CPU UTIL]  0.00
   ```

## 5. Run

For running the PyTorch application, make sure SPEL is built and ndc_dev_mgmt is running on device. To make the matmul use the hardware GEMM kernel, you need to have `ENABLE_CMMDC_HW_MM_FP32=1` while launching the application; otherwise the operation will fall back to CPU. One example for running GEMM through PyTorch:

```python
import torch
import torch_spel

A = torch.empty(4, 8, device='spel:0')
A.fill_(7)

B = torch.empty(8, 2, device='spel:0')
B.fill_(9)

C = torch.matmul(A, B)
C_ref = torch.matmul(A.cpu(), B.cpu())

print(C)
print(C_ref)
```

sampled output from the host console with `ENABLE_CMMDC_HW_MM_FP32`:

```

[I605 04:35:01.337773856 SpelBackendInit.cpp:25] Registering and resolving SPEL backends...
[I605 04:35:01.337824062 SpelRegistry.cpp:96] [torch_spel] Adding backend to registry map: cmmdc_hw
[I605 04:35:01.337837018 SpelRegistry.cpp:102] [torch_spel] Backend 'cmmdc_hw' succesfully added to map.
[I605 04:35:01.337842397 SpelRegistry.cpp:96] [torch_spel] Adding backend to registry map: openreg
[I605 04:35:01.337844965 SpelRegistry.cpp:102] [torch_spel] Backend 'openreg' succesfully added to map.
[I605 04:35:01.337848589 SpelRegistry.cpp:166] [torch_spel] Initializing SPEL backends
[I605 04:35:01.337852310 SpelRegistry.cpp:170] [torch_spel] Running init function for backend 'cmmdc_hw'
[DEBUG]	cmmdc_hw_init
[DEBUG]	[ndcInitPlatform:30]
[DEBUG]	[ndcInitPlatform:132] region 0 already registered, skipping duplicate
[DEBUG]	[ndcInitPlatform:134] Registered dax region: start=0x65f80000000 size=0x800000000 label=dax12.0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	NDC device count: 1
[DEBUG]	[ndcGetDevice:59]
[DEBUG]	[ndcGetDeviceName:74]
[DEBUG]	Device[0]: name='ndc_mem12.0'
[DEBUG]	[ndcGetDevice:59]
[DEBUG]	[ndcGetDeviceName:74]
[DEBUG]	Selected device[0]: name='ndc_mem12.0'
[DEBUG]	[ndcCreateContext:46]
[DEBUG]	[ndcCreateContext:72] ndc_mem12.0:region0
[DEBUG]	[ndcCreateModule:39]
[DEBUG]	Loading kernel binary: build/third_party/cmmdc_hw/kernels/gemm_main
[DEBUG]	[ndcLoadModule:66]
[DEBUG]	[set_new_func:77] hash length: 32
[DEBUG]	[set_new_func:87] part: 0x3604bba3ce89caa4, func_id: 0x               0
[DEBUG]	[set_new_func:87] part: 0x b09e085a30c03f6, func_id: 0x3604bba3ce89caa4
[DEBUG]	[set_new_func:87] part: 0x4a458698dcb68f76, func_id: 0x3d0d5b266d85c952
[DEBUG]	[set_new_func:87] part: 0x5f4ecacf4958693a, func_id: 0x7748ddbeb1334624
[DEBUG]	[set_new_func:91] XOR-ed hash: 0x28061771f86b2f1e
[DEBUG]	[ndcGetFunc:379]
[DEBUG]	Successfully loaded kernel: gemm_main
[DEBUG]	Loaded 1 kernel binaries
[DEBUG]	[ndcMemGetInfo:57]
[DEBUG]	[ndcMemGetInfo:92] Region 0: Total memory: 34357641216 bytes, Free memory: 34357641216 bytes, Allocated memory: 0 bytes
[DEBUG]	Memory: total=34357641216, free=34357641216
[I605 04:35:01.345652793 SpelRegistry.cpp:180] [torch_spel] Initialized backend 'cmmdc_hw' successfully
[I605 04:35:01.345665560 SpelRegistry.cpp:170] [torch_spel] Running init function for backend 'openreg'
[I605 04:35:01.345668279 SpelRegistry.cpp:184] [torch_spel] Backend 'openreg' has no init function, adding to map without calling init
[I605 04:35:01.345670350 SpelRegistry.cpp:189] [torch_spel] Building global device mapping
[I605 04:35:01.345674494 SpelRegistry.cpp:120] [torch_spel] Querying device_count for backend 'cmmdc_hw'
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	Got device_count=1
[I605 04:35:01.345678005 SpelRegistry.cpp:136] [torch_spel] Backend 'cmmdc_hw' has 1 devices to be added to global device map
[I605 04:35:01.345682903 SpelRegistry.cpp:144] [torch_spel] Backend 'cmmdc_hw' mapped to global indices [0, 0]
[I605 04:35:01.345685710 SpelRegistry.cpp:120] [torch_spel] Querying device_count for backend 'openreg'
[I605 04:35:01.345688551 SpelRegistry.cpp:136] [torch_spel] Backend 'openreg' has 2 devices to be added to global device map
[I605 04:35:01.345690647 SpelRegistry.cpp:144] [torch_spel] Backend 'openreg' mapped to global indices [1, 2]
[I605 04:35:01.345692768 SpelRegistry.cpp:198] [torch_spel] Backend initialization and device mapping complete. Total devices: 3
[I605 04:35:01.351726406 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.351750269 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.351755865 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=128
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.351918824 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::fill_
[I605 04:35:01.352062752 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.352072296 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x1560600, src=0x7edeb9812000, nbytes=128, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.354247580 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.354258826 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb9812000, src=0x1560600, nbytes=128, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.354278841 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.354282764 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.354284972 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=64
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.354319729 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::fill_
[I605 04:35:01.354329455 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.354332854 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x162e840, src=0x7edeb94eb000, nbytes=64, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.354341729 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.354344938 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb94eb000, src=0x162e840, nbytes=64, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.354419561 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.354423980 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.354426082 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=32
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.354460513 SpelComputeOps.cpp:102] [torch_spel] Calling SPEL mm.out (2d matmul)
[DEBUG]	Starting 2d matmul on cmmdc_hw
[DEBUG]	a: shape=[4,8], strides=[8,1], data=0x7edeb9812000, dtype=float32
b: shape=[8,2], strides=[2,1], data=0x7edeb94eb000, dtype=float32
out: shape=[4,2], strides=[2,1], data=0x7edeb8e5d000, dtype=float32[DEBUG]	Allocating per-step buffers
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	Copying FP32 inputs to device buffers
[DEBUG]	Getting device pointers for data buffers
[DEBUG]	  a_f32=0x7edeb9812000, b_f32=0x7edeb94eb000, c_f32=0x7edeb8e5d000
[DEBUG]	[ndcMemGetDevicePointer:205]
[DEBUG]	[ndcMemGetDevicePointer:241] Region 0: HostVA: 139495060086784, DevicePA: 2097152 0x200000
[DEBUG]	[ndcMemGetDevicePointer:205]
[DEBUG]	[ndcMemGetDevicePointer:241] Region 0: HostVA: 139495056781312, DevicePA: 2101248 0x201000
[DEBUG]	[ndcMemGetDevicePointer:205]
[DEBUG]	[ndcMemGetDevicePointer:241] Region 0: HostVA: 139495049908224, DevicePA: 2105344 0x202000
[DEBUG]	  a_d_ptr=0x200000, b_d_ptr=0x201000, c_d_ptr=0x202000
[DEBUG]	Populating kernel args
[DEBUG]	Getting device pointer for args
[DEBUG]	[ndcMemGetDevicePointer:205]
[DEBUG]	[ndcMemGetDevicePointer:241] Region 0: HostVA: 139495048790016, DevicePA: 2109440 0x203000
[DEBUG]	Using global NDC context
[DEBUG]	Launching with global function
[DEBUG]	[ndcLaunchFunc:405]
[DEBUG]	Slot 0: occupied: , activated , size: 926344, identifier: 0x15ef1fa0c85a116a
[DEBUG]	Slot 1: occupied: , activated , size: 926344, identifier: 0x28061771f86b2f1e
[DEBUG]	Kernel is already loaded
[DEBUG]	Slot 0: occupied: , activated , size: 926344, identifier: 0x15ef1fa0c85a116a
[DEBUG]	Slot 1: occupied: , activated , size: 926344, identifier: 0x28061771f86b2f1e
[DEBUG]	Slot 1: occupied: , activated , size: 926344, identifier: 0x28061771f86b2f1e
[DEBUG]	Kernel is already activated
[DEBUG]	[write_to_enqueue:267] (0x8000)
[DEBUG]	I need enqueue lock (0x8000)
[DEBUG]	I got enqueue lock (0x8000)
[DEBUG]	HEAD, TAIL: 1, 1
Not Full! head: 1, tail: 1
[DEBUG]	Write to Tail
[DEBUG]	Successfully wrote to file. 0x8000
[DEBUG]	[read_from_resp_queue:316]
[DEBUG]	[read_from_resp_queue:346] identifier: 0xb000, status: 0x0 (0x8000)
[DEBUG]	Freeing per-step buffers
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8d4c000 56
[I605 04:35:01.451037974 SpelComputeOps.cpp:139] [torch_spel] Called mm.out for SPEL device, return code: 0
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.451071707 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.451075865 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x1560600, src=0x7edeb9812000, nbytes=128, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.451085474 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.451088585 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x162e840, src=0x7edeb94eb000, nbytes=64, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.451942601 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.451951450 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.451968015 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::abs
[I605 04:35:01.451977063 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.451979795 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x3691040, src=0x7edeb8e5d000, nbytes=32, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.451988067 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452071608 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.452074846 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=32
[DEBUG]	[ndcMemAlloc:105]
[I605 04:35:01.452113142 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452117221 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8d4c000, src=0x162de00, nbytes=32, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452163274 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.452166996 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.452168931 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=8
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452203999 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ne
[I605 04:35:01.452212188 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452219185 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x162de00, src=0x7edeb8d4c000, nbytes=32, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452227343 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452230397 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x162e100, src=0x7edeb8d4b000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452277901 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452281444 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8d4b000, src=0x162e100, nbytes=8, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452308095 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.452311569 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.452313531 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=8
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452350090 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::eq
[I605 04:35:01.452357497 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452359916 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829d80, src=0x7edeb8e5d000, nbytes=32, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452366264 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452369072 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829e00, src=0x7edeb8e5d000, nbytes=32, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452374492 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452377294 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x162de80, src=0x7edeb8d4a000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452396066 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452399315 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8d4a000, src=0x162de80, nbytes=8, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452422617 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.452426075 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.452427998 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=8
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452456757 SpelComputeOps.cpp:221] [torch_spel] Calling SPEL mul.out
[I605 04:35:01.452463221 SpelComputeOps.cpp:77] [torch_spel] Called mul.out for SPEL device, return code: 2
[I605 04:35:01.452466454 SpelComputeOps.cpp:83] [torch_spel] mul.out operation or tensor dtype is not supported for this spel backend, falling back to CPU
[I605 04:35:01.452468663 SpelComputeOps.cpp:241] [torch_spel] Using cpu fallback for mul.out
[I605 04:35:01.452473695 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452475829 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829e80, src=0x7edeb8d23000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452482338 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452485084 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829ec0, src=0x7edeb8d4a000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452490955 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452493574 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829f00, src=0x7edeb8d4b000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452508466 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452511439 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8d23000, src=0x6829e80, nbytes=8, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8d4a000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8d4a000 8
[DEBUG]	ptr=0x7edeb8d4b000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8d4b000 8
[DEBUG]	ptr=0x7edeb8d4c000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8d4c000 32
[I605 04:35:01.452599506 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.452604513 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.452606563 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=8
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452630258 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ne
[I605 04:35:01.452637393 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452639815 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829e00, src=0x7edeb8e5d000, nbytes=32, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452645910 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452648765 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682a140, src=0x7edeb8d4c000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452661490 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452668383 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8d4c000, src=0x682a140, nbytes=8, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452702236 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.452706251 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.452708192 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=8
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452732876 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::bitwise_and
[I605 04:35:01.452739802 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452742082 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682a140, src=0x7edeb8d23000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452748747 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452751479 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682a480, src=0x7edeb8d4c000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452757488 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452760128 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682a4c0, src=0x7edeb8d4b000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452769794 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452772769 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8d4b000, src=0x682a4c0, nbytes=8, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8d23000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8d23000 8
[DEBUG]	ptr=0x7edeb8d4c000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8d4c000 8
[I605 04:35:01.452844173 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::masked_select
[I605 04:35:01.452851400 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452853805 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829d80, src=0x7edeb8e5d000, nbytes=32, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452860367 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.452863240 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682a680, src=0x7edeb8d4b000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.452975942 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.452979870 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=32
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453015964 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453019732 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8d4c000, src=0x3691040, nbytes=32, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8d4b000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8d4b000 8
[I605 04:35:01.453055963 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.453060100 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453064255 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::abs
[I605 04:35:01.453070074 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453072336 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829d80, src=0x7edeb8d4c000, nbytes=32, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453078883 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453085990 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.453088415 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=32
[DEBUG]	[ndcMemAlloc:105]
[I605 04:35:01.453111732 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453115128 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8d4b000, src=0x3691040, nbytes=32, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453141034 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.453144649 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=64
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453168898 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453172186 Copy.cpp:164] [torch_spel] _copy_from slow path (CPU staging)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829e00, src=0x7edeb8d4b000, nbytes=32, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8d4a000, src=0x162e840, nbytes=64, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8d4b000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8d4b000 32
[I605 04:35:01.453245128 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::min
[I605 04:35:01.453252940 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453255376 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x162e840, src=0x7edeb8d4a000, nbytes=64, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453287123 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.453290404 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=8
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453311193 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453314518 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8d4b000, src=0x6829b00, nbytes=8, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453335667 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::max
[I605 04:35:01.453341863 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453344253 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x162e840, src=0x7edeb8d4a000, nbytes=64, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453355721 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.453358664 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=8
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453378947 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453382205 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8d23000, src=0x6829c80, nbytes=8, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453476997 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.453481562 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.453483555 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=4
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453510429 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ceil
[I605 04:35:01.453517775 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453520124 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cc80, src=0x7edeb8d4c000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453526179 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453528957 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cd80, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453545088 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453548225 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8840000, src=0x682cd80, nbytes=4, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453563836 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.453571260 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.453573258 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=1
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453596907 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ne
[I605 04:35:01.453603364 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453605603 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682a680, src=0x7edeb8d4c000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453611646 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453614252 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cf00, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453620354 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453622942 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682d000, src=0x7edeb883f000, nbytes=1, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453637894 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453640951 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb883f000, src=0x682d000, nbytes=1, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8840000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8840000 4
[DEBUG]	ptr=0x7edeb883f000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb883f000 1
[I605 04:35:01.453703500 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.453707603 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.453709361 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=4
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453730513 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ceil
[I605 04:35:01.453737174 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453739398 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829b00, src=0x7edeb8d4c004, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453744983 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453747620 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829c80, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453754085 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453760503 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8840000, src=0x6829c80, nbytes=4, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453770527 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.453773757 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.453775536 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=1
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453800168 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ne
[I605 04:35:01.453806186 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453808247 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cc80, src=0x7edeb8d4c004, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453813826 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453816392 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829c80, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453822511 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453825026 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682d180, src=0x7edeb883f000, nbytes=1, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453831504 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453834350 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb883f000, src=0x682d180, nbytes=1, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8840000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8840000 4
[DEBUG]	ptr=0x7edeb883f000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb883f000 1
[I605 04:35:01.453878752 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.453882765 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.453884561 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=4
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453904732 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ceil
[I605 04:35:01.453910816 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453913012 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829b00, src=0x7edeb8d4c008, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453922207 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453924974 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682d000, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453931190 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453933970 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8840000, src=0x682d000, nbytes=4, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453942967 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.453946094 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.453947826 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=1
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453969299 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ne
[I605 04:35:01.453975176 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453977257 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682a180, src=0x7edeb8d4c008, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453982653 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453985230 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682d000, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453990855 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.453993391 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cc80, src=0x7edeb883f000, nbytes=1, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.453999674 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454014439 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb883f000, src=0x682cc80, nbytes=1, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8840000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8840000 4
[DEBUG]	ptr=0x7edeb883f000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb883f000 1
[I605 04:35:01.454060877 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.454064828 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.454069292 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=4
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454090123 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ceil
[I605 04:35:01.454096329 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454098539 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cd80, src=0x7edeb8d4c00c, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454104034 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454106657 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829c80, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454112915 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454115650 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8840000, src=0x6829c80, nbytes=4, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454124582 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.454127729 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.454129456 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=1
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454151869 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ne
[I605 04:35:01.454157627 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454159724 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829b00, src=0x7edeb8d4c00c, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454165064 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454167694 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829c80, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454173344 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454175900 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cf00, src=0x7edeb883f000, nbytes=1, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454182091 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454184882 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb883f000, src=0x682cf00, nbytes=1, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8840000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8840000 4
[DEBUG]	ptr=0x7edeb883f000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb883f000 1
[I605 04:35:01.454230322 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.454237514 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.454239439 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=4
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454258087 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ceil
[I605 04:35:01.454263995 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454266157 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682d000, src=0x7edeb8d4c010, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454271475 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454274124 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cc80, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454280303 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454283039 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8840000, src=0x682cc80, nbytes=4, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454291932 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.454295066 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.454296787 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=1
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454318343 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ne
[I605 04:35:01.454324127 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454326250 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cd80, src=0x7edeb8d4c010, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454331567 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454334163 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cc80, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454339811 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454342415 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682a680, src=0x7edeb883f000, nbytes=1, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454348690 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454354302 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb883f000, src=0x682a680, nbytes=1, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8840000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8840000 4
[DEBUG]	ptr=0x7edeb883f000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb883f000 1
[I605 04:35:01.454400125 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.454404023 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.454405803 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=4
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454425306 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ceil
[I605 04:35:01.454431222 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454433419 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682a180, src=0x7edeb8d4c014, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454438779 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454441419 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829c80, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454447536 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454450283 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8840000, src=0x6829c80, nbytes=4, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454458786 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.454461849 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.454463581 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=1
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454487090 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ne
[I605 04:35:01.454492703 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454494836 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682d000, src=0x7edeb8d4c014, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454500132 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454502717 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829c80, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454508407 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454514763 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cd80, src=0x7edeb883f000, nbytes=1, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454521401 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454524228 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb883f000, src=0x682cd80, nbytes=1, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8840000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8840000 4
[DEBUG]	ptr=0x7edeb883f000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb883f000 1
[I605 04:35:01.454573274 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.454577153 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.454578974 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=4
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454599550 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ceil
[I605 04:35:01.454605600 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454607779 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682d180, src=0x7edeb8d4c018, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454613180 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454615751 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829b00, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454621881 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454624645 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8840000, src=0x6829b00, nbytes=4, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454633136 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.454636233 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.454637939 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=1
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454663723 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ne
[I605 04:35:01.454669348 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454671497 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682a180, src=0x7edeb8d4c018, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454676760 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454682443 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cc80, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454688427 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454690963 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682d000, src=0x7edeb883f000, nbytes=1, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454697159 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454699987 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb883f000, src=0x682d000, nbytes=1, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8840000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8840000 4
[DEBUG]	ptr=0x7edeb883f000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb883f000 1
[I605 04:35:01.454744161 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.454748048 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.454749859 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=4
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454767649 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ceil
[I605 04:35:01.454773541 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454775700 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829c80, src=0x7edeb8d4c01c, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454781114 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454783732 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cd80, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454789816 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454792547 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8840000, src=0x682cd80, nbytes=4, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454801212 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.454804367 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.454806112 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=1
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454826391 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::ne
[I605 04:35:01.454835764 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454837936 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682d180, src=0x7edeb8d4c01c, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454843356 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454845924 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cd80, src=0x7edeb8840000, nbytes=4, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454851577 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454854141 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682a180, src=0x7edeb883f000, nbytes=1, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454860405 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454863146 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb883f000, src=0x682a180, nbytes=1, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8840000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8840000 4
[DEBUG]	ptr=0x7edeb883f000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb883f000 1
[I605 04:35:01.454931288 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.454935762 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.454937576 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=8
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454962613 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::div
[I605 04:35:01.454969112 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454971430 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682a680, src=0x7edeb8d23000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454977628 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454980188 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682a180, src=0x7edeb8d4b000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.454985805 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.454988400 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cc80, src=0x7edeb8840000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.455011048 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.455017802 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8840000, src=0x682cc80, nbytes=8, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.455049257 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.455053079 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.455054884 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=1
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.455083818 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::gt
[I605 04:35:01.455090583 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.455092819 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682a180, src=0x7edeb8840000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.455099603 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.455102328 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829b40, src=0x7edeb883f000, nbytes=1, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.455113094 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.455116138 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb883f000, src=0x6829b40, nbytes=1, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8840000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8840000 8
[DEBUG]	ptr=0x7edeb883f000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb883f000 1
[I605 04:35:01.455167764 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.455171907 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.455173738 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=1
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.455196256 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::gt
[I605 04:35:01.455202675 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.455205006 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cd80, src=0x7edeb8d23000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.455210655 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.455213300 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829e80, src=0x7edeb8840000, nbytes=1, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.455221051 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.455226664 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8840000, src=0x6829e80, nbytes=1, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8840000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8840000 1
[I605 04:35:01.455265602 Minimal.cpp:24] [torch_spel] Called empty_memory_format
[I605 04:35:01.455269659 SpelDeviceAllocator.cpp:143] [torch_spel] Allocate called
[I605 04:35:01.455271445 SpelDeviceAllocator.cpp:22] [torch_spel] Device malloc called
[DEBUG]	nbytes=1
[DEBUG]	[ndcMemAlloc:105]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.455294002 Minimal.cpp:131] [torch_spel] Running cpu fallback for aten::lt
[I605 04:35:01.455300467 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.455302741 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829b00, src=0x7edeb8d4b000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.455308313 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.455310923 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x682cc80, src=0x7edeb8840000, nbytes=1, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.455326813 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.455329858 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=0)
[DEBUG]	cmmdc_hw_memcpy: dst=0x7edeb8840000, src=0x682cc80, nbytes=1, direction=0
[DEBUG]	cmmdc_hw_memcpy: H2D - calling ndcMemcpyHtoD
[DEBUG]	cmmdc_hw_memcpy: H2D - ndcMemcpyHtoD completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8d4c000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8d4c000 32
[DEBUG]	ptr=0x7edeb8d4a000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8d4a000 64
[DEBUG]	ptr=0x7edeb8d4b000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8d4b000 8
[DEBUG]	ptr=0x7edeb8d23000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8d23000 8
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.455530918 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.455536078 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829b00, src=0x7edeb8e5d000, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.455576606 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.455580644 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829b00, src=0x7edeb8e5d008, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.455605977 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.455613397 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829b00, src=0x7edeb8e5d010, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I605 04:35:01.455635874 Copy.cpp:92] [torch_spel] Called _copy_from
[I605 04:35:01.455639545 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
tensor([[504., 504.],
        [504., 504.],
        [504., 504.],
        [504., 504.]], device='spel:0')
tensor([[504., 504.],
        [504., 504.],
        [504., 504.],
        [504., 504.]])
[DEBUG]	cmmdc_hw_memcpy: dst=0x6829b00, src=0x7edeb8e5d018, nbytes=8, direction=1
[DEBUG]	cmmdc_hw_memcpy: D2H - calling ndcMemcpyDtoH
[DEBUG]	cmmdc_hw_memcpy: D2H - ndcMemcpyDtoH completed successfully
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	ptr=0x7edeb8840000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8840000 1
[DEBUG]	ptr=0x7edeb9812000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb9812000 128
[DEBUG]	ptr=0x7edeb94eb000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb94eb000 64
[DEBUG]	ptr=0x7edeb8e5d000
[DEBUG]	[ndcMemFree:160]
[DEBUG]	Free 0x7edeb8e5d000 32


```

sampled output from the hardware console with `ENABLE_CMMDC_HW_MM_FP32`:

```                                                                       
[CPU UTIL]  0.00[Log] Execute kernel                                                  
[LOG] command: /devmgmt/1/28061771f86b2f1e.bin 0x203000                               
                                                                                      
[LOG] cmd done                                                                        
[CPU UTIL]  0.00
```



sampled output (with `ENABLE_CMMDC_HW_MM_FP32`) from the hardware console should look like this for the first run:

```
[CPU UTIL]  0.00
[Log] Load kernel
[Debug] slot index: 2, size: 0xe2288, base_addr: 0x207000, identifier: 0x15ef1fa0c85a116a
[Req][1]: [id: 0x8000] [opcode: 0x01] [field: 0xe228800000002 0xe2288 0x15ef1fa0c85a116a] [addr: 0x207000 0x0]
0xffff90200000, 4194304
```


If you don't enable `ENABLE_CMMDC_HW_MM_FP32` or any other kernels while running the application, `torch.matmul` will fall back to CPU.


On the host side logs, the CPU gemm code is invoked:

```
[I604 16:17:59.767345685 SpelComputeOps.cpp:151] [torch_spel] Using cpu fallback for mm.out
...
[I604 16:17:59.772288723 Copy.cpp:92] [torch_spel] Called _copy_from
[I604 16:17:59.772293160 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
[DEBUG]	dst=0x6a96e00, src=0x734c3a35d010, nbytes=8, direction=1
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[DEBUG]	device_index=0
[DEBUG]	Setting current NDC device with dev_id=0
[DEBUG]	[ndcGetDeviceCount:47]
[I604 16:17:59.772319570 Copy.cpp:92] [torch_spel] Called _copy_from
[I604 16:17:59.772323781 Copy.cpp:157] [torch_spel] _copy_from fast path (direction=1)
tensor([[504., 504.],
        [504., 504.],
        [504., 504.],
        [504., 504.]], device='spel:0')
tensor([[504., 504.],
        [504., 504.],
        [504., 504.],
        [504., 504.]])
```

On the device side, you can observe the CPU usage but no device kernel executed

```
[CPU UTIL]  0.00
[CPU UTIL]  5.55
[CPU UTIL]  0.00
```


## 6. Hardware Dependencies Setup

This section provides detailed instructions for setting up the complete hardware environment for the Marvell StructeraA device.

### 1. Docker Environment Setup

To build the Linux kernel for execution on ARM cores and the ARM kernel binary for offloading, it is necessary to configure the Docker environment. Please unzip the Marvell SDK provided in the zip file and use it.

**Usage:**
```bash
$ cd marvell-sdk/
$ zcat marvell_structera_docker.tar.gz | sudo docker load
$ sudo docker images
REPOSITORY TAG IMAGE ID CREATED SIZE
marvell:structera b3c04e55c0dd 8 days ago 28.4GB
...
$ sudo docker run -it --name <container name> marvell:structera /bin/bash
hojin@bfec5f344494:~/sdk$ exit
$ sudo docker ps -a
CONTAINER ID IMAGE COMMAND CREATED STATUS PORTS NAMES
...
6853a2d02fd3 marvell:structera "/bin/bash" 2 minutes ago Exited (0) About a minute ago <container name>
...
$ sudo docker start <container name>
<container name>
$ sudo docker exec -it <container name> /bin/bash
hojin@bfec5f344494:~/sdk$ git config --global http.sslverify "false"
```

### 2. NDC SW Build and Installation

As the host/device interface has changed from MMIO registers to CXL memory (0x0-0x200000, 2MB region), the NDC SW has been updated as follows:

#### 2.1 NDC Driver

The NDC driver now reserves the initial 2MB region and excludes it from the general pool management area.

Copy the drivers/ndc/ directory from the linux-next repo, modify the Makefile to match the Linux kernel of the currently booted host, and use the resulting pnm.ko file after running make.

**Repo:** [internal link removed]
**Branch:** pnm-poc-linux (commit id 2eb7308)

**Usage (@Host):**
```bash
# Note: Execute the following in the environment where the system's installed Linux kernel was built
$ cd /path/to/workspace/
$ git clone --branch pnm-poc-linux [internal link removed]
$ cp -r ./linux-next/drivers/ndc ./
$ cd ndc
$ rm -f Makefile
$ vi Makefile # Enter the following content:
obj-m := pnm.o
KDIR ?= /lib/modules/$(shell uname -r)/build
PWD := $(shell pwd)
all:
	$(MAKE) -C $(KDIR) M=$(PWD) modules
clean:
	$(MAKE) -C $(KDIR) M=$(PWD) clean
$ sudo make
$ ls pnm.ko
pnm.ko
$ sudo insmod ./pnm.ko
$ lsmod | grep pnm
pnm 24576  0
$ ls /dev/pnm
/dev/pnm
```

#### 2.2 NDC API

2MB CXL memory interface used by the Marvell StructeraA device. We are currently exploring various methods to improve performance, so the code may be unstable. Please be advised that simultaneous access by multiple threads to a single device may cause instability or risks.

**Repo:** [internal link removed]
**Branch:** levelzero-rebase-v2 (commit id: 3a97b9d)

**NDC API Build:**
```bash
$ cd /path/to/workspace/
$ git clone [internal link removed]
$ cd ndc-api
$ git checkout levelzero-rebase-v2
$ mkdir build && cd build
$ cmake .. -DREGION_SRC=IOMEM
$ make -j
```

**Create /etc/ndc.conf required for operation:**
```bash
$ vi /etc/ndc.conf # Enter the following (adjust based on the number of devices; ndc_memX.0 must match daxX.0, and regionY must be in sequential order starting from 0)
ndc_mem0.0 region0
ndc_mem1.0 region1
ndc_mem9.0 region2
ndc_mem10.0 region3
```

#### 2.3 ARM Kernel Binary for Offloading

You need to build a kernel to run on the ARM platform. Since the kernel can be transferred from x86 to the device via the NDC API, you can build the kernel on an x86 machine using a cross-compiler.

**Compile example:**
```bash
aarch64-linux-gnu-gcc -O3 -mcpu=neoverse-v2 -ffast-math -fopenmp -static -s ./fused_attention_main_fp16_f32.c -o ./fused_attention -lm
```

#### 2.4 Dev. Mgmt. S/W

After ARM cross-compiling ndc_reg_init and ndc_dev_mgmt, they must be reflected in the Linux kernel image to be loaded onto the MRVL SA.

**Repo:** [internal link removed]
**Tag:** v0.1.0-alpha.1+20250920

**Usage:**
```bash
$ sudo docker exec -it <container name> /bin/bash
hojin@bfec5f344494:~/sdk$ cd ~/workspace
(optional) hojin@bfec5f344494:~/workspace$ git clone --branch support-mrvl-structera-a [internal link removed]
hojin@bfec5f344494:~/workspace$ cd cndc-dsk/dev_mgmt/
hojin@bfec5f344494:~/workspace/cndc-dsk/dev_mgmt$ ~/workspace/aarch64-linux-muslcross/bin/aarch64-linux-musl-gcc -static -O2 -s -o ndc_dev_mgmt ndc_dev_mgmt_no_thread.c
hojin@bfec5f344494:~/workspace/cndc-dsk/dev_mgmt$ ~/workspace/aarch64-linux-muslcross/bin/aarch64-linux-musl-gcc -static -O2 -s -o ndc_reg_init ndc_reg_init.c -DMRVL
hojin@c5f1c46e2cbf:~/workspace/cndc-dsk/dev_mgmt$ file ndc_reg_init ndc_dev_mgmt
ndc_reg_init: ELF 64-bit LSB pie executable, ARM aarch64, version 1 (SYSV), static-pie linked, stripped
ndc_dev_mgmt: ELF 64-bit LSB pie executable, ARM aarch64, version 1 (SYSV), static-pie linked, stripped
```

### 3. MRVL SA Setup

#### 3.1 Linux Kernel Image for MRVL SA

To create a Linux kernel image to be loaded onto the MRVL SA, execute edk2_arm_kernel.sh within a Docker environment. This script automatically clones and builds the required Linux 6.6.69 code.

The process is performed under the ~/workspace/build/ directory within Docker, and ~/workspace/initramfs/ serves as the root directory when the MRVL SA boots. If you have ARM binaries to use on the MRVL SA, copy them to a path such as ~/workspace/initramfs/opt/ and then run the build.sh script to regenerate the Image.

```bash
$ sudo docker exec -it <container name> /bin/bash
hojin@bfec5f344494:~/sdk$ cd ~/workspace
# 1) For the first kernel build
hojin@bfec5f344494:~/workspace$ sudo ./edk2_arm_kernel.sh
hojin@bfec5f344494:~/workspace$ file build/linux-6.6.69/arch/arm64/boot/Image
build/linux-6.6.69/arch/arm64/boot/Image: Linux kernel ARM64 boot executable Image, littleendian, 4K pages
# ------- For the first boot, you only need to perform up to this point -------- #
# 2) If the kernel build is already done and you want to recreate the Image after adding files to initramfs/
hojin@bfec5f344494:~$ cd ~/workspace/build/
hojin@bfec5f344494:~/workspace/build$ vi build.sh # Enter the following content:
#!/bin/bash
rm linux-6.6.69/arch/arm64/boot/Image
cd linux-6.6.69
ARCH=arm64 CROSS_COMPILE="/home/user/workspace/aarch64-linux-musl-cross/bin/aarch64-linux-musl-" make -j$(nproc) Image dtbs modules
hojin@c5f1c46e2cbf:~/workspace/build$ chmod +x build.sh
# Example: If you are including binaries built in the '2.4 Dev. Mgmt. S/W' section, place them under ./initramfs/opt/
hojin@bfec5f344494:~/workspace/build$ sudo cp ~/workspace/cndc-dsk/dev_mgmt/ndc_dev_mgmt ./initramfs/opt/
hojin@c5f1c46e2cbf:~/workspace/build$ sudo cp ~/workspace/cndc-dsk/dev_mgmt/ndc_reg_init ./initramfs/opt/
hojin@bfec5f344494:~/workspace/build$ sudo ./build.sh # Regenerates the Image without a full kernel build
 CALL scripts/checksyscalls.sh
 GEN usr/initramfs_data.cpio
 GZIP usr/initramfs_inc_data
 AS usr/initramfs_data.o
 AR usr/built-in.a
 AR built-in.a
 AR vmlinux.a
 LD vmlinux.o
 OBJCOPY modules.builtin.modinfo
 GEN modules.builtin
 MODPOST Module.symvers
 UPD include/generated/utsversion.h
 CC init/version-timestamp.o
 LD .tmp_vmlinux.kallsyms1
 NM .tmp_vmlinux.kallsyms1.syms
 KSYMS .tmp_vmlinux.kallsyms1.S
 AS .tmp_vmlinux.kallsyms1.o
 LD .tmp_vmlinux.kallsyms2
 NM .tmp_vmlinux.kallsyms2.syms
 KSYMS .tmp_vmlinux.kallsyms2.S
 AS .tmp_vmlinux.kallsyms2.o
 LD vmlinux
 NM System.map
 SORTTAB vmlinux
 OBJCOPY arch/arm64/boot/Image
```

#### 3.2 Load Linux Kernel

The Linux kernel image cross-compiled for ARM must be booted on the MRVL SA.

```bash
$ cd /path/to/workspace/
(Previously executed command) git clone [internal link removed]
$ cd marvell-sdk/structera-generic-25.07-sdk/sources/cxl-host-tools/apps/
$ cd mrvl_cci_lib/ && make -j && cd ..
$ cd iliad_core_mgmt/ && make -j
$ ./iliad_core_mgmt -h
ERROR: '-m' <Device> option must be provided!
Iliad Core Management Application
... (Help text omitted) ...
# Change all MRVL SA to Device DAX mode
$ sudo daxctl reconfigure-device -m devdax all -f
# Reset the ARM core of MRVL SA
$ sudo ./iliad_core_mgmt -m mem0 -r
# Copy the previously built ARM Linux Kernel Image
$ sudo docker cp <container name>:/home/user/workspace/build/linux-6.6.69/arch/arm64/boot/Image .
# If multiple devices are connected to the system, check the mapping between memX and regionY via sysfs.
# For example, to find the memX device connected to daxX.0:
$ sudo cat /proc/iomem
...
207f000000-e43fffffff : CXL Window 0
 207f000000-287fffffff : Reserved
 2080000000-287fffffff : region0 # Check region ID connected to daxX.0: region0
 2080000000-287fffffff : dax0.0
...
$ cat /sys/bus/cxl/devices/region0/target0 # Check target of region0
decoder11.0
$ readlink -f /sys/bus/cxl/devices/decoder11.0 # Check endpoint number: endpoint11
/sys/devices/platform/ACPI0017:00/root0/port1/endpoint11/decoder11.0
$ readlink -f /sys/bus/cxl/devices/endpoint11/uport # Check uport of endpoint: mem2
/sys/devices/pci0000:29/0000:29:02.0/0000:2a:00.0/mem2
# Note: The daxX.0 <=> memY mapping can be verified using /path/to/cndc-dsk/example/faiss/scripts/cxl_region_mem_map.sh
# Based on the memX <-> daxY.Z information found above, boot the MRVL SA ARM core with the Image.
# (In this example, mem2 <-> dax0.0)
$ sudo ./iliad_core_mgmt -m mem2 -l ./Image -D dax0.0
```

Once MRVL SA boot is complete (boot logs and shell access are available via minicom on /dev/ttyUSB0 of a PC connected via USB cable), execute ndc_reg_init and ndc_dev_mgmt sequentially.

**Usage (MRVL SA Serial Environment):**
```bash
~ # cd opt/
/opt # ./ndc_reg_init
*** All NDC Registers are initialized ***
Please boot the host.
Device management should be executed only after the host system has fully completed booting.
/opt # ./ndc_dev_mgmt &
This device management should be executed only after the host system has fully completed booting.
dir: /devmgmt/0/.
dir: /devmgmt/1/.
dir: /devmgmt/2/.
dir: /devmgmt/3/.
*** All kernel slot paths are initialized ***
*** All NDC Registers are mapped ***
```

### 4. Application Setup and Execution

The setup process is now complete. You can now proceed to develop and execute your applications and kernels. The kernel should be cross-compiled, and the application should be implemented to create functions using that kernel. For detailed guidance, please refer to the sample application code test_ndc.c in NDC API repo's example directory and its corresponding kernel sample.c in NDC API repo's example/kernel directory.
