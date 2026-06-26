"""Load and validate evaluation datasets from JSON files."""

import json
from pathlib import Path
from models.eval_sample import EvalDataset


def load_eval_dataset(path: str | Path) -> EvalDataset:
    """Load an evaluation dataset from a JSON file.

    Args:
        path: Path to the JSON file.

    Returns:
        Validated EvalDataset instance.

    Raises:
        FileNotFoundError: If the file doesn't exist.
        pydantic.ValidationError: If the JSON doesn't match the schema.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Eval dataset not found: {path}")

    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    return EvalDataset.model_validate(raw)