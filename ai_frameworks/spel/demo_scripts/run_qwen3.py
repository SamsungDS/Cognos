import argparse
import os
import sys
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer


def parse_args():
    parser = argparse.ArgumentParser(description="Run Qwen3-0.6B inference")
    parser.add_argument(
        "--device",
        type=str,
        default="cpu",
        choices=["cpu", "spel"],
        help="Device to run the model on (default: cpu)",
    )
    parser.add_argument(
        "--backend",
        type=str,
        default=None,
        help="SPEL backend name to target (only used with --device spel). "
        "Use --list-backends to see available backends.",
    )
    parser.add_argument(
        "--list-backends",
        action="store_true",
        help="List all registered SPEL backends and their device indices, then exit.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate model output and exit non-zero if incorrect. For use in CI.",
    )
    parser.add_argument(
        "--profile",
        action="store_true",
        help="Profile inference with the legacy autograd profiler and print a "
        "table sorted by self device time (only meaningful with --device spel).",
    )
    return parser.parse_args()


def list_backends():
    """Print all registered SPEL backends and their device indices."""

    mapping = torch.spel.get_backend_mapping()
    if not mapping:
        print("No SPEL backends are currently registered.")
        return
    print(f"{'Index':<8} Backend")
    print("-" * 30)
    for idx in sorted(mapping):
        print(f"{idx:<8} {mapping[idx]}")


def resolve_spel_device(backend_name):
    """Return the 'spel:<index>' device string for the given backend name.

    Raises SystemExit with a helpful message if the backend is not found.
    """
    mapping = torch.spel.get_backend_mapping()
    # mapping is {device_index: backend_name}
    for idx, name in mapping.items():
        if name == backend_name:
            return f"spel:{idx}"
    available = ", ".join(mapping.values()) if mapping else "(none)"
    print(f"Error: backend '{backend_name}' not found. Available: {available}", file=sys.stderr)
    sys.exit(1)


def load_model(model_path, device, dtype):
    tokenizer = AutoTokenizer.from_pretrained(model_path)
    model = AutoModelForCausalLM.from_pretrained(model_path, dtype=dtype)
    model.to(device)
    model.eval()
    return tokenizer, model


def run_inference(tokenizer, model, prompt, profile=False):
    messages = [{"role": "user", "content": prompt}]
    text = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,
    )
    print(text)

    model_inputs = tokenizer([text], return_tensors="pt").to(model.device)

    def _generate():
        with torch.no_grad():
            return model.generate(**model_inputs, max_new_tokens=8)

    if profile:
        from torch.autograd.profiler import profile as autograd_profile

        is_spel = model.device.type == "spel"
        # torch.spel.profile() toggles backend timestamp collection for its
        # scope; the autograd profiler must nest inside it so spel device
        # timestamps resolve. Use a no-op context for non-spel devices.
        import contextlib

        spel_ctx = torch.spel.profile() if is_spel else contextlib.nullcontext()
        with spel_ctx:
            with autograd_profile(
                use_device="spel" if is_spel else None
            ) as prof:
                generated_ids = _generate()
            sort_key = "self_device_time_total" if is_spel else "self_cpu_time_total"
            print(prof.key_averages().table(sort_by=sort_key, row_limit=25))
    else:
        generated_ids = _generate()

    output_ids = generated_ids[0][len(model_inputs.input_ids[0]):].tolist()

    # Find end of <think> block (token 151668 == </think>)
    try:
        index = len(output_ids) - output_ids[::-1].index(151668)
    except ValueError:
        index = 0

    thinking_content = tokenizer.decode(output_ids[:index], skip_special_tokens=True).strip("\n")
    content = tokenizer.decode(output_ids[index:], skip_special_tokens=True).strip("\n")
    return thinking_content, content


def main():
    args = parse_args()

    if args.list_backends:
        list_backends()
        return

    if args.device == "spel":
        if args.backend is not None:
            device = resolve_spel_device(args.backend)
        else:
            device = "spel"
    else:
        if args.backend is not None:
            print("Warning: --backend is ignored when --device is not 'spel'", file=sys.stderr)
        device = "cpu"

    current_dir = os.path.dirname(os.path.abspath(__file__))
    model_path = os.path.join(current_dir, "qwen3-0.6B")
    dtype = torch.float32

    print(f"Running qwen3-0.6B on {device}")
    tokenizer, model = load_model(model_path, device, dtype)
    print(model.__class__.__module__)

    _, content = run_inference(
        tokenizer, model, "What is the capital of France?", profile=args.profile
    )
    print("content:", content)

    if args.check:
        expected = "Paris"
        if expected.lower() not in content.lower():
            print(f"FAIL: expected '{expected}' in output, got: {content!r}", file=sys.stderr)
            sys.exit(1)
        print(f"PASS: output contains '{expected}'")


if __name__ == "__main__":
    main()
