"""Run the unchanged VK-only benchmark against an explicitly named local model."""
import json, os, sys
from pathlib import Path
from scripts import qwen_vk_meaning as m
from scripts import qwen_vk_random_benchmark as benchmark

MODELS = {
    "Qwen3.5-9B-Q8_0": "809626574d0cb43d4becfa56169980da2bb448f2299270f7be443cb89d0a6ae4",
    "Qwen3.5-9B-Q6_K_L": "23a91e941634ce922058558cd6c055ed8440ba710daee57613b12a2da7356111",
    "Qwen3.5-4B-Q4_K_M": "217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14",
}

def main():
    name = os.environ["VK_TRIAL_MODEL"]
    if name not in MODELS:
        raise ValueError("unapproved local experimental model")
    m.MODEL = name
    output = Path(sys.argv[sys.argv.index("--output") + 1])
    try:
        benchmark.main()
    finally:
        if output.exists():
            result = json.loads(output.read_text())
            result.update(model=name, weights_sha256=MODELS[name],
                          context_tokens=int(os.environ["VK_TRIAL_CONTEXT"]),
                          runtime="llama.cpp b13159", temperature=0,
                          model_input_keys=["text","published"])
            output.write_text(json.dumps(result,ensure_ascii=False,indent=2))

if __name__ == "__main__":
    main()
