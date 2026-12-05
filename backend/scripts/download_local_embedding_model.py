from __future__ import annotations

from pathlib import Path

from huggingface_hub import snapshot_download

MODEL_ID = "intfloat/multilingual-e5-small"
MODEL_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
DESTINATION = Path(__file__).resolve().parents[1] / "models" / "multilingual-e5-small"


def main() -> int:
    path = Path(
        snapshot_download(
            repo_id=MODEL_ID,
            revision=MODEL_REVISION,
            local_dir=DESTINATION,
            allow_patterns=[
                "LICENSE*",
                "README.md",
                "config.json",
                "tokenizer.json",
                "tokenizer_config.json",
                "special_tokens_map.json",
                "onnx/model.onnx",
            ],
        )
    )
    required = [path / "onnx" / "model.onnx", path / "tokenizer.json"]
    missing = [str(file) for file in required if not file.is_file()]
    if missing:
        raise SystemExit("Model download incomplete; missing: " + ", ".join(missing))
    print(f"Downloaded {MODEL_ID}@{MODEL_REVISION} to {path}")
    print("Inference uses local ONNX Runtime CPU only; no inference API is called.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
