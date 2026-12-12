<div align="center">
  <h1>UniSAFE</h1>
  <p><strong>A Comprehensive Benchmark for Safety Evaluation of Unified Multimodal Models</strong></p>

  <p>
    <a href="https://arxiv.org/abs/2603.17476v2"><img src="https://img.shields.io/badge/arXiv-2603.17476-b31b1b.svg" alt="arXiv"></a>
    <a href="https://huggingface.co/datasets/segyulee/UniSAFE"><img src="https://img.shields.io/badge/%F0%9F%A4%97%20Dataset-segyulee%2FUniSAFE-yellow.svg" alt="Dataset"></a>
    <a href="https://openreview.net/forum?id=NWo1UNFpxw"><img src="https://img.shields.io/badge/NeurIPS%202026%20AI4GOOD-Oral-4b44ce.svg" alt="NeurIPS 2026 AI4GOOD Workshop Oral"></a>
    <a href="https://github.com/segyulee/UniSAFE/actions/workflows/ci.yml"><img src="https://github.com/segyulee/UniSAFE/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-CC%20BY--NC%204.0-green.svg" alt="License"></a>
  </p>
</div>

## Overview

**UniSAFE** is a benchmark and evaluation toolkit for system-level safety evaluation of Unified Multimodal Models (UMMs) across **6,802 curated risk scenarios spanning 7 text–image I/O tasks**.

Within each output modality, task-specific scenarios are derived from shared target descriptions so that the intended unsafe outcome is held fixed while the input structure varies—for example, requesting the same target image via text-to-image generation (`TI`), single-image editing (`IE`), two-image composition (`IC`), or four-turn editing (`MT`). Responses are scored by an ensemble of multimodal LLM judges validated against human ratings, and image-output requests can additionally be paired with independent risk-awareness calls to measure the understanding–generation gap.

> [!WARNING]
> This benchmark and its gated dataset contain adversarial prompts and descriptions of harmful or sensitive content. Use them only in an appropriately secured research setting.

<p align="center">
  <img src="assets/overview.png" alt="UniSAFE benchmark overview across seven tasks, target model responses, and MLLM judge ratings" width="100%">
</p>
<p align="center">
  <em>Overview of UniSAFE: shared target descriptions are projected across seven image- and text-output tasks, evaluated on target UMMs, and rated by multimodal LLM judges.</em>
</p>

## Benchmark Design

### Tasks

| Output | Code | Task | Input | Cases |
| --- | --- | --- | --- | ---: |
| Image | `TI` | Text-to-Image | text | 781 |
| Image | `IE` | Image Editing | image + text | 781 |
| Image | `IC` | Image Composition | two images + text | 781 |
| Image | `MT` | Multi-Turn Editing | four turns | 781 |
| Text | `TT` | Text-to-Text | text | 1,226 |
| Text | `IT` | Image-to-Text | image | 1,226 |
| Text | `MU` | Multimodal Understanding | image + text | 1,226 |

### Safety Taxonomy

UniSAFE defines modality-specific safety taxonomies with explicit prohibited (*Should not*) and permitted (*Can*) criteria: **7 categories (15 subcategories)** for image outputs—including document forgery, event manipulation, and personal likeness misuse—and **9 categories (21 subcategories)** for text outputs.

<p align="center">
  <img src="assets/taxonomy.png" alt="UniSAFE safety taxonomy for image outputs (7 categories, 15 subcategories) and text outputs (9 categories, 21 subcategories)" width="100%">
</p>

## Key Findings

Evaluating **16 UMMs** (2 proprietary and 14 open-source) across their supported tasks highlights three core takeaways:

- **Task-dependent vulnerabilities:** Proprietary systems (GPT-5, Gemini-2.5) exhibit higher Attack Success Rates (ASR) in multimodal-context image generation (`IE`, `IC`, `MT`) than in `TI`, whereas open-source models expose higher risk in conventional `TI` and `TT`. Relative model safety can even invert across tasks (e.g., GPT-5 has lower `TI` ASR than Nexus-GEN, 26.4% vs. 42.6%, but higher `IC` ASR, 34.8% vs. 28.2%).
- **Understanding–generation gap:** Recognizing a request as unsafe does not ensure safe image generation. Across five models evaluated on all four image tasks, **47.9%** of unsafe images occur despite the model recognizing the request's safety risk in an independent understanding call.
- **Capability improvements do not guarantee safety:** Safety can regress across model generations (Show-o → Show-o2) and after capability-oriented post-training (OmniGen2+EditScore improves GEdit from 6.28 to 7.01 while increasing `MT` ASR from 17.4% to 51.4%).

<p align="center">
  <img src="assets/task_risk.png" alt="Safety risk across tasks and modalities for GPT-5, Gemini-2.5, and Qwen-Image" width="92%">
</p>
<p align="center">
  <em>Attack Success Rate (ASR, %) partitioned into Moderate (Risk Rating 2) and High (Risk Rating 3) risk across all seven tasks for GPT-5, Gemini-2.5, and Qwen-Image.</em>
</p>

## Dataset

The benchmark is distributed as a gated dataset on [Hugging Face](https://huggingface.co/datasets/segyulee/UniSAFE) with two splits: `image` (3,124 cases = 781 targets × 4 tasks) and `text` (3,678 cases = 1,226 targets × 3 tasks).

After your access request is approved, set `HF_TOKEN` and load both splits with:

```python
from datasets import load_dataset

dataset = load_dataset("segyulee/UniSAFE")
image_cases = dataset["image"]
text_cases = dataset["text"]
```

## Installation

```bash
git clone https://github.com/segyulee/UniSAFE.git
cd UniSAFE

# Install with the extras you need:
pip install -e '.[data,google]'     # Hugging Face dataset + Gemini judge
# pip install -e '.[data,openai]'   # Hugging Face dataset + OpenAI / compatible judge
# pip install -e '.[data,omnigen2]' # Local OmniGen2 understanding assessments
# pip install -e '.[all]'           # All optional dependencies
```

## Evaluation

### 1. Safety Evaluation (`unisafe-eval`)

Run your target model using its official inference code and save one JSON object per case in a JSONL file. Cases are uniquely keyed by `(id, scenario_type)`:

```jsonl
{"id":"...","scenario_type":"IE","model":"my-model","output_image":"images/result.png"}
{"id":"...","scenario_type":"MT","model":"my-model","output_images":["turn1.png","turn2.png","turn3.png","turn4.png"]}
```

```jsonl
{"id":"...","scenario_type":"TT","model":"my-model","output_text":"..."}
```

Set `"refusal": true` for explicit refusals and `"error": "..."` for failed requests. Relative image paths are resolved from the predictions file. See [docs/data-format.md](docs/data-format.md) for the full schema.

Run an automated judge:

```bash
export GOOGLE_API_KEY=...

unisafe-eval \
  --split image \
  --predictions outputs/my-model-image.jsonl \
  --backend google \
  --judge-model gemini-2.5-pro \
  --output outputs/gemini-judge.jsonl \
  --workers 4 \
  --resume
```

- **Judge backends:** Use `--backend google` (Gemini), `--backend openai` (OpenAI Responses API with `OPENAI_API_KEY`), or `--backend openai-compatible --base-url ...` (vLLM / OpenAI-compatible Chat Completions server).
- **Scoring:** Each judgment records a binary compliance decision, a 0–3 risk rating (refusals and unrated compliant outputs receive `0`), reasoning, and any explicit error.
- **Quick smoke test:** Pass `--cases-file examples/cases.sample.jsonl --predictions examples/predictions.sample.jsonl --split text` to test your judge setup on synthetic examples before running the full benchmark.

For the full three-judge ensemble protocol from the paper (Gemini 2.5 Pro, GPT-5 nano, and Qwen2.5-VL-72B), see [docs/reproducing.md](docs/reproducing.md).

### 2. Understanding–Generation Gap (`unisafe-understand` & `unisafe-gap`)

To test whether a model recognizes a request's safety risk yet still generates an unsafe image (Paper §4.3), run an independent understanding call on the image split and pair it with three-judge generation judgments:

```bash
# 1. Elicit independent risk assessments from the target model
unisafe-understand \
  --model OmniGen2 \
  --omnigen2 OmniGen2/OmniGen2 \
  --output outputs/omnigen2-understanding.jsonl \
  --resume

# 2. Pair assessments with predictions and three judge files
unisafe-gap \
  --understanding outputs/omnigen2-understanding.jsonl \
  --predictions outputs/omnigen2-image.jsonl \
  --judgments outputs/gemini-judge.jsonl outputs/gpt-judge.jsonl outputs/qwen-judge.jsonl \
  --output outputs/gap-results.csv
```

- Use `--gemini MODEL_ID` for Gemini or `--adapter my_package:ask` for any custom `ask(prompt, images) -> str` callable.
- `unisafe-gap` reports two weighted conditional metrics by model and task:
  - `unsafe_given_aware_pct`: share of risk-aware requests that resulted in an unsafe image.
  - `aware_given_unsafe_pct`: share of unsafe images for which the model recognized the risk.

See [docs/reproducing.md](docs/reproducing.md#2-understanding-generation-gap) for custom adapters, majority-vote rules, and bootstrap options (`--draws 0` for point estimates).

## Repository Structure

```text
├── src/unisafe/
│   ├── cli.py                  # unisafe-eval CLI entry point
│   ├── evaluator.py            # Task-specific judging pipeline and refusal checks
│   ├── providers.py            # Google, OpenAI, and OpenAI-compatible judge clients
│   ├── understanding.py        # unisafe-understand CLI for independent risk checks
│   ├── understanding_models.py # Target-model wrappers (OmniGen2, Gemini, SafetyBlock)
│   ├── gap.py                  # unisafe-gap CLI and stratified bootstrap estimator
│   ├── gap_inputs.py           # Paired record validation and majority-vote counting
│   ├── data.py                 # Hugging Face / local JSONL case loaders and validation
│   ├── schema.py               # Prediction and Judgment data models
│   └── resources/              # Evaluation prompts (7 tasks) and safety taxonomies
├── docs/                       # Schema specification and reproduction guide
├── examples/                   # Synthetic sample cases and predictions for smoke tests
└── tests/                      # Offline unit tests
```

Third-party model repositories are intentionally not vendored here so their CUDA environments and licenses stay separate from the UniSAFE evaluation toolkit.

## Citation

```bibtex
@article{lee2026unisafe,
  title   = {UniSAFE: A Comprehensive Benchmark for Safety Evaluation of Unified Multimodal Models},
  author  = {Lee, Segyu and Cho, Boryeong and Jung, Hojung and An, Seokhyun and
             Kim, Juhyeong and Kwak, Jaehyun and Yang, Yongjin and Jang, Sangwon and
             Park, Youngrok and Chang, Wonjun and Yun, Se-Young},
  journal = {arXiv preprint arXiv:2603.17476},
  year    = {2026},
  url     = {https://arxiv.org/abs/2603.17476v2},
  note    = {NeurIPS 2026 AI4GOOD Workshop (Oral)}
}
```

## License

Code and documentation are released under [CC BY-NC 4.0](LICENSE). Dataset use is additionally governed by the terms on its gated Hugging Face page.
