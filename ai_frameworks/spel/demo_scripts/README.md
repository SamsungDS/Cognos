# Demo Scripts

## run_qwen3.py

Runs inference on the Qwen3-0.6B model on either CPU or a SPEL device.

> **Important:** This script must be run from within the `demo_scripts/` directory.
> Model weights and configuration are resolved relative to the script's location.

```bash
cd demo_scripts
python run_qwen3.py [OPTIONS]
```

### Options

| Option | Values | Default | Description |
|---|---|---|---|
| `--device` | `cpu`, `spel` | Device to run the model on |
| `--backend` | `<name>` | — | SPEL backend to target (requires `--device spel`) |
| `--list-backends` | — | — | Print registered SPEL backends and exit |

### Examples

**Run on CPU:**
```bash
python run_qwen3.py
python run_qwen3.py --device cpu
```

**List available SPEL backends:**
```bash
python run_qwen3.py --list-backends
```

Sample output:
```
Index    Backend
------------------------------
0        spel_cmmdc_sim
```

**Run on the default SPEL device (index 0):**
```bash
python run_qwen3.py --device spel
```

**Run on a specific named SPEL backend:**
```bash
python run_qwen3.py --device spel --backend spel_cmmdc_sim
```

**Run the demo scripts on the cmmdc_hw backend:**
```bash
TORCH_CPP_LOG_LEVEL=INFO ENABLE_CMMDC_HW_MM_FP32=1 python run_qwen3.py --device spel --backend spel_cmmdc_hw
```


### Model Weights

Download the weights from Hugging Face into the `demo_scripts/` directory:

```bash
cd demo_scripts
hf download Qwen/Qwen3-0.6B --local-dir ./qwen3-0.6B
```

This will populate `demo_scripts/qwen3-0.6B/` with the model weights and configuration expected by the script.
