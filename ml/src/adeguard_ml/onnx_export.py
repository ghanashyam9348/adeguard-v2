import tempfile
from pathlib import Path

import numpy as np
import torch
from adeguard.ml.onnx import load_classifier
from onnxruntime.quantization import QuantType, quantize_dynamic


class Logits(torch.nn.Module):
    def __init__(self, model: torch.nn.Module) -> None:
        super().__init__()
        self.model = model

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        return self.model(input_ids=input_ids, attention_mask=attention_mask).logits


def check_parity(model: torch.nn.Module, exported: Path) -> None:
    """Fail unless the export matches the original on shapes and padding it was not traced with."""
    predict = load_classifier(exported)
    rng = np.random.default_rng(0)
    for batch, tokens, padding in ((1, 7, 0), (3, 40, 12), (5, 200, 90)):
        ids = rng.integers(1000, 20000, (batch, tokens))
        mask = np.ones_like(ids)
        if padding:
            ids[0, -padding:] = mask[0, -padding:] = 0
        with torch.inference_mode():
            expected = model(torch.from_numpy(ids), torch.from_numpy(mask)).numpy()
        np.testing.assert_allclose(predict(ids, mask), expected, atol=1e-3)


def export(model: torch.nn.Module, target: Path) -> None:
    """Write an 8-bit ONNX model that takes any batch size and length."""
    wrapped = Logits(model.eval())
    # Two distinct tensors: the exporter merges inputs that are the same object, which silently
    # wires the token ids into the attention mask.
    example = (torch.randint(1000, 20000, (2, 16)), torch.ones(2, 16, dtype=torch.long))
    axes = {0: torch.export.Dim("batch"), 1: torch.export.Dim("tokens")}
    with tempfile.TemporaryDirectory() as scratch:
        full = Path(scratch) / "full.onnx"
        torch.onnx.export(
            wrapped,
            example,
            full,
            input_names=["input_ids", "attention_mask"],
            output_names=["logits"],
            dynamic_shapes=(axes, axes),
            dynamo=True,
            verbose=False,  # its progress messages crash on Windows consoles
        )
        check_parity(wrapped, full)
        quantize_dynamic(
            full, target, weight_type=QuantType.QInt8, op_types_to_quantize=["MatMul", "Gather"]
        )
