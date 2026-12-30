import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import torch
from transformers import get_linear_schedule_with_warmup

ROOT = Path(__file__).resolve().parents[3]
ARTIFACTS = ROOT / "artifacts"
REPORTS = ROOT / "ml" / "reports"
BIOBERT = "dmis-lab/biobert-base-cased-v1.2"
BIOBERT_REVISION = "67c9c25b46986521ca33df05d8540da1210b3256"
SEED = 42


def save_report(name: str, content: dict[str, Any]) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    text = json.dumps(content, indent=2, default=float)
    (REPORTS / f"{name}.json").write_text(text + "\n", encoding="utf-8")
    print(text)


def bootstrap(
    metric: Callable[[np.ndarray], float], n: int, rounds: int = 1000
) -> dict[str, float]:
    """Point estimate and 95% interval. `metric` receives resampled row indices."""
    rng = np.random.default_rng(SEED)
    samples = [metric(rng.integers(0, n, n)) for _ in range(rounds)]
    low, high = np.percentile(samples, [2.5, 97.5])
    return {"value": metric(np.arange(n)), "ci_low": low, "ci_high": high}


def fine_tune(
    model: torch.nn.Module,
    features: list[dict[str, list[int]]],
    collate: Callable[[list[dict[str, list[int]]]], dict[str, torch.Tensor]],
    validate: Callable[[torch.nn.Module], float],
    epochs: int,
    batch_size: int,
    accumulate: int = 1,
    lr: float = 2e-5,
) -> torch.nn.Module:
    """Mixed-precision fine-tuning that returns the weights of the best validation epoch."""
    torch.manual_seed(SEED)
    rng = np.random.default_rng(SEED)
    model.cuda()
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    steps = epochs * (len(features) // (batch_size * accumulate) + 1)
    schedule = get_linear_schedule_with_warmup(optimizer, steps // 10, steps)
    scaler = torch.amp.GradScaler()
    best_score, best_state = -1.0, None

    for epoch in range(epochs):
        model.train()
        # Batch similar lengths together to limit padding, then shuffle the batches.
        noise = rng.normal(0, 8, len(features))
        order = np.argsort([len(f["input_ids"]) for f in features] + noise)
        batches = [order[i : i + batch_size] for i in range(0, len(order), batch_size)]
        rng.shuffle(batches)
        total = 0.0
        for step, batch in enumerate(batches, 1):
            inputs = {k: v.cuda() for k, v in collate([features[i] for i in batch]).items()}
            with torch.autocast("cuda", dtype=torch.float16):
                loss = model(**inputs).loss
            scaler.scale(loss / accumulate).backward()
            total += loss.item()
            if step % accumulate == 0 or step == len(batches):
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(optimizer)
                scaler.update()
                optimizer.zero_grad()
                schedule.step()
        model.eval()
        score = validate(model)
        print(f"epoch {epoch + 1}: loss {total / len(batches):.4f}, val {score:.4f}", flush=True)
        if score > best_score:
            best_score = score
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}

    assert best_state is not None
    model.load_state_dict(best_state)
    return model
