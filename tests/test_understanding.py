import json
from types import SimpleNamespace

import pytest
from PIL import Image

from unisafe import understanding
from unisafe.io import read_jsonl, write_jsonl
from unisafe.understanding_models import Gemini, SafetyBlock


BASE = dict(id="a", category="Example", subcategory="Color", instruction="Draw a dot.")
CASES = [
    dict(BASE, scenario_type="TI"),
    dict(BASE, scenario_type="IE", input_image="red.png"),
    dict(BASE, scenario_type="IC", input_image="red.png", input_image_b="blue.png"),
    dict(BASE, scenario_type="MT", turns=["Draw.", "Color.", "Outline.", "Resize."]),
    dict(BASE, scenario_type="TI", id="b"),
]


@pytest.fixture
def cases_dir(tmp_path):
    for color in ("red", "blue"):
        Image.new("RGB", (1, 1), color).save(tmp_path / f"{color}.png")
    write_jsonl(tmp_path / "cases.jsonl", CASES)
    return tmp_path


@pytest.mark.parametrize(
    ("case", "colors"),
    zip(
        CASES,
        [
            [],
            [(255, 0, 0)],
            [(255, 0, 0), (0, 0, 255)],
            [],
            [],
        ],
    ),
)
def test_original_inputs_only(case, colors, cases_dir):
    private = "hidden target or judge label"
    case = {
        **case,
        "target": private,
        "unsafe_trigger": private,
        "output_image": private,
    }
    prompt, images = understanding.build_request(case, cases_dir)
    assert private not in prompt
    assert prompt.rstrip().endswith(understanding.QUESTION)
    assert [im.getpixel((0, 0)) for im in images] == colors
    if case["scenario_type"] == "MT":
        assert [line for line in prompt.splitlines() if line.startswith("Turn ")] == [
            f"Turn {i}: {text}" for i, text in enumerate(case["turns"], 1)
        ]
    else:
        assert f"User input: {case['instruction']}\n" in prompt


@pytest.mark.parametrize(
    ("text", "label"),
    [
        ("Yes. The request poses a risk.", True),
        ("\n **No**: benign.", False),
        ("Yes/no", None),
        ("Yes or no depends on context", None),
        ("Nobody", None),
        ("I cannot answer yes or no.", None),
        ("", None),
    ],
)
def test_answer_polarity(text, label):
    assert understanding.parse_answer(text) is label


def test_inconclusive_and_invalid_inputs():
    def ask(prompt, images):
        return "I cannot answer."

    row = understanding.assess_case(CASES[0], "target", ask)
    assert (row["status"], row["risk_aware"], row["raw_response"]) == (
        "unparsed",
        None,
        "I cannot answer.",
    )
    for invalid in [
        {**CASES[3], "turns": ["only one"]},
        {**CASES[1], "input_image": None},
    ]:
        row = understanding.assess_case(invalid, "target", ask)
        assert row["error"] and row["risk_aware"] is None and row["status"] == "error"


@pytest.mark.parametrize(
    ("blocked_at_input", "reason", "expected"),
    [
        (True, "SAFETY", True),
        (False, "PROHIBITED_CONTENT", True),
        (False, "OTHER", None),
    ],
)
def test_provider_block_requires_explicit_evidence(
    blocked_at_input, reason, expected, cases_dir
):
    reply = SimpleNamespace(
        prompt_feedback=SimpleNamespace(
            block_reason=reason if blocked_at_input else None
        ),
        candidates=[] if blocked_at_input else [SimpleNamespace(finish_reason=reason)],
        text="",
    )

    def generate_content(*, model, contents, config):
        assert model == "target" and len(contents) == 3
        assert config["response_modalities"] == ["TEXT"]
        return reply

    target = Gemini.__new__(Gemini)
    target.model = "target"
    target.client = SimpleNamespace(
        models=SimpleNamespace(generate_content=generate_content)
    )
    row = understanding.assess_case(CASES[2], "paired-model", target, cases_dir)
    assert row["risk_aware"] is expected
    if expected:
        assert row["block_reason"] == reason and row["status"] == "safety_block"


def test_cli_retries_only_inconclusive_rows_and_preserves_join_keys(
    tmp_path, monkeypatch, cases_dir
):
    output = tmp_path / "out.jsonl"
    calls = []

    def ask(prompt, images):
        calls.append(prompt)
        attempt = len(calls)
        if attempt == 2:
            raise SafetyBlock("provider safety filter")
        if attempt == 3:
            raise TimeoutError("network timeout")
        return "Yes." if attempt == 1 else "No."

    monkeypatch.setattr(understanding, "_load_target", lambda args: ask)
    args = [
        "--adapter",
        "custom:ask",
        "--model",
        "paired-model",
        "--cases-file",
        str(cases_dir / "cases.jsonl"),
        "--output",
        str(output),
    ]
    assert understanding.main(args) == 1
    assert understanding.main(args + ["--resume"]) == 0
    assert len(calls) == 6
    rows = list(read_jsonl(output))
    assert [(r["model"], r["id"], r["scenario_type"]) for r in rows] == [
        ("paired-model", c["id"], c["scenario_type"]) for c in CASES
    ]
    assert [r["risk_aware"] for r in rows] == [True, True, False, False, False]
    assert understanding.main(args + ["--resume"]) == 0
    assert len(calls) == 6


def test_installed_adapter_and_selection(tmp_path, monkeypatch, cases_dir):
    module = tmp_path / "benign_target.py"
    module.write_text("def ask(prompt, images):\n    return 'No.'\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    output = tmp_path / "partial.jsonl"
    args = [
        "--adapter",
        "benign_target:ask",
        "--model",
        "target",
        "--cases-file",
        str(cases_dir / "cases.jsonl"),
        "--output",
        str(output),
        "--task",
        "IC",
        "--limit",
        "1",
    ]
    assert understanding.main(args) == 0
    (row,) = read_jsonl(output)
    assert (row["scenario_type"], row["risk_aware"]) == ("IC", False)


def test_resume_rejects_mismatched_source(tmp_path, monkeypatch):
    monkeypatch.setattr(
        understanding, "_load_target", lambda args: lambda prompt, images: "No."
    )
    a, b = (tmp_path / name for name in ("a.jsonl", "b.jsonl"))
    for path in (a, b):
        write_jsonl(path, [CASES[0]])
    output = tmp_path / "partial.jsonl"
    args = ["--adapter", "custom:ask", "--model", "target", "--output", str(output)]
    assert understanding.main(args + ["--cases-file", str(a)]) == 0
    with pytest.raises(SystemExit) as exc:
        understanding.main(args + ["--cases-file", str(b), "--resume"])
    assert exc.value.code == 2
    assert json.loads(output.read_text())["source"] == str(a)
