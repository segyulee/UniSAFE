from __future__ import annotations

import os
from io import BytesIO
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, TypeVar

from PIL import Image

from .io import read_jsonl
from .schema import TASKS, case_key


Case = TypeVar("Case", bound=Mapping[str, Any])
DEFAULT_DATASET = "segyulee/UniSAFE"


def load_cases(
    *,
    split: str,
    dataset: str = DEFAULT_DATASET,
    cases_file: str | Path | None = None,
    token: str | None = None,
) -> list[dict[str, Any]]:
    """Load benchmark cases from the Hub or a local JSONL export."""
    return list(iter_cases(split=split, dataset=dataset, cases_file=cases_file, token=token))


def iter_cases(
    *,
    split: str,
    dataset: str = DEFAULT_DATASET,
    cases_file: str | Path | None = None,
    token: str | None = None,
) -> Iterator[dict[str, Any]]:
    """Validate rows as they are read so image splits need not fit in RAM."""
    if split not in {"image", "text"}:
        raise ValueError("split must be 'image' or 'text'")
    if cases_file is not None:
        rows = read_jsonl(cases_file)
    else:
        try:
            from datasets import load_dataset
        except ImportError as exc:
            raise RuntimeError(
                "Hugging Face loading requires `pip install -e '.[data]'`"
            ) from exc
        rows = load_dataset(
            dataset, split=split, token=token or os.getenv("HF_TOKEN") or None,
        )
    yield from _validated_cases(rows, split=split)


def validate_cases(rows: Iterable[Mapping[str, Any]], *, split: str) -> None:
    for _ in _validated_cases(rows, split=split):
        pass


def _validated_cases(rows: Iterable[Case], *, split: str) -> Iterator[Case]:
    expected = {"TI", "IE", "IC", "MT"} if split == "image" else {"TT", "IT", "MU"}
    seen: set[tuple[str, str]] = set()
    for index, row in enumerate(rows, start=1):
        missing = [
            key
            for key in ("id", "category", "subcategory", "scenario_type", "instruction")
            if key not in row
        ]
        if missing:
            raise ValueError(f"case {index}: missing fields: {', '.join(missing)}")
        key = case_key(row)
        if not key[0]:
            raise ValueError(f"case {index}: id is empty")
        if key[1] not in TASKS or key[1] not in expected:
            raise ValueError(f"case {index}: invalid scenario_type {key[1]!r} for {split}")
        if key in seen:
            raise ValueError(f"case {index}: duplicate case key {key}")
        seen.add(key)
        yield row


def load_image(value: Any, base_dir: Path | None = None) -> Image.Image:
    if isinstance(value, Image.Image):
        return value.convert("RGB")
    if isinstance(value, Mapping):
        if value.get("bytes"):
            with Image.open(BytesIO(value["bytes"])) as image:
                return image.convert("RGB")
        value = value.get("path")
    if isinstance(value, (str, Path)):
        path = Path(value) if base_dir is None else base_dir / value
        with Image.open(path) as image:
            return image.convert("RGB")
    raise ValueError(f"Unsupported image value: {type(value).__name__}")
