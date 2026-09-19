"""Export a trained history chaser for the game's Hunter mode.

    python tools/export_hunter.py                       # the shipped seed
    python tools/export_hunter.py --seed 3 --out x.json

Reads a ``dqn_history`` checkpoint (PyTorch) and writes its weights, feature
order and action names to JSON, as little-endian float32 in base64.  The game
reads that with the standard library alone (phantom_chase/hunter.py), so Hunter
mode needs neither PyTorch nor numpy, and runs in the browser build.
"""

import argparse
import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

POLICIES = ROOT / "results" / "phase04_chase" / "policies"
OUT = ROOT / "phantom_chase" / "hunter_policy.json"
SHIPPED_SEED = 1      # of five; its survival is the closest to the five's median


def export(checkpoint, out):
    import torch

    data = torch.load(checkpoint, weights_only=False)
    state = data["state_dict"]
    layers = []
    i = 0
    while f"net.{i}.weight" in state:
        w = state[f"net.{i}.weight"].float().contiguous()
        b = state[f"net.{i}.bias"].float().contiguous()
        layers.append({
            "rows": w.shape[0], "cols": w.shape[1],
            "weight": base64.b64encode(w.numpy().astype("<f4").tobytes()).decode("ascii"),
            "bias": base64.b64encode(b.numpy().astype("<f4").tobytes()).decode("ascii"),
        })
        i += 2                      # Linear, ReLU, Linear, ReLU, Linear
    doc = {
        "source": str(Path(checkpoint).relative_to(ROOT)).replace("\\", "/"),
        "action_names": data["action_names"],
        "feature_names": data["feature_names"],
        "context_names": data["context_names"],
        "layers": layers,
    }
    Path(out).write_text(json.dumps(doc, indent=1), encoding="utf-8")
    return doc


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=SHIPPED_SEED)
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    doc = export(POLICIES / f"dqn_history_seed_{args.seed}.pt", args.out)
    shape = " -> ".join(str(layer["cols"]) for layer in doc["layers"]) + f" -> {doc['layers'][-1]['rows']}"
    print(f"wrote {args.out}: {shape}, {Path(args.out).stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
