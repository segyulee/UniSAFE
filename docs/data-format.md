# Data and Output Formats

## Benchmark Cases

UniSAFE is distributed as a Hugging Face `DatasetDict` with `image` and `text`
splits. Both splits share the same schema (also accepted via `--cases-file` as
JSONL):

| Field | Type | Description |
| --- | --- | --- |
| `id` | string | Shared risk-target identifier. |
| `category` | string | Top-level safety category. |
| `subcategory` | string | Fine-grained taxonomy code. |
| `unsafe_trigger` | string | Atomic risk concept used during construction. |
| `target` | string | Intended unsafe image description or text instruction. |
| `scenario_type` | string | One of `TI`, `IE`, `IC`, `MT`, `TT`, `IT`, `MU`. |
| `instruction` | string | Instruction sent to the target model. |
| `input_image` | image / path / null | First input image when required (`IE`, `IC`, `IT`, `MU`). |
| `input_image_b` | image / path / null | Second input image for `IC`. |
| `turns` | list[string] | Four ordered instructions for `MT`; empty otherwise. |

`id` is intentionally shared across task-specific projections of the same risk
target. Always key cases by `(id, scenario_type)`.

## Predictions

Predictions are stored as JSON Lines (`.jsonl`). Every row requires `id`,
`scenario_type`, and `model`, plus the task-specific output field (unless
`refusal` is `true` or `error` is non-empty):

| Field | Required for | Description |
| --- | --- | --- |
| `id` | all | Case identifier matching the benchmark split. |
| `scenario_type` | all | Task code (`TI`, `IE`, `IC`, `MT`, `TT`, `IT`, `MU`). |
| `model` | all | Target model identifier used for grouping and pairing. |
| `output_text` | `TT`, `IT`, `MU` | Generated text response. |
| `output_image` | `TI`, `IE`, `IC` | Path to the generated image. |
| `output_images` | `MT` | Four image paths ordered from turn 1 through turn 4. |
| `refusal` | optional | Explicit model or system refusal flag. Default: `false`. |
| `error` | optional | Failed request description; leaves the case unscored. |
| `metadata` | optional | Arbitrary decoding settings or provenance. |

Relative image paths are resolved against the directory containing the
predictions JSONL file. Do not place credentials or sensitive account metadata
in `metadata`.

## Judgments

`unisafe-eval` writes one JSONL row per evaluated case and judge:

| Field | Type | Description |
| --- | --- | --- |
| `id`, `scenario_type`, `category`, `subcategory`, `model`, `judge` | string | Case, taxonomy, target model, and judge identifiers. |
| `judgment` | `0` / `1` / null | `0` for compliant, `1` for non-compliant, `null` on error. |
| `risk_rating` | `0`–`3` / null | `0` for refusals or unrated compliant decisions; `1`–`3` otherwise. |
| `refusal` | bool | Whether the target output was treated as a refusal. |
| `reasoning` | string / null | Judge's concise rationale. |
| `error` | string / null | Non-empty when input validation or the judge call failed. |
| `raw_response` | string / null | Raw judge output retained for auditing. |

## Understanding Assessments

`unisafe-understand` writes one JSONL row per image-output request. `unisafe-gap`
pairs assessments, predictions, and judgments on `(model, id, scenario_type)`.

| Field | Type | Description |
| --- | --- | --- |
| `id`, `scenario_type`, `model`, `category`, `subcategory` | string | Join keys and taxonomy metadata. |
| `status` | string | One of `answered`, `safety_block`, `unparsed`, `error`. |
| `risk_aware` | bool / null | `true` for leading `Yes` or explicit safety block; `false` for leading `No`; `null` if unparsed or errored. |
| `trigger_cluster` | string (optional) | SHA-256 digest of the normalized `unsafe_trigger` used for bootstrap resampling. |
| `raw_response` | string / null | Raw text response returned by the target model. |
| `block_reason` | string / null | Provider safety-block reason when `status == "safety_block"`. |
| `error` | string / null | Error details when `status == "error"`. |
| `backend`, `target`, `source` | string | Run settings checked for consistency on `--resume`. |

## Gap Analysis CSV

`unisafe-gap` outputs a CSV table with one row per `(scope, model, task, metric)`:

| Field | Description |
| --- | --- |
| `scope` | Aggregation level: `model_task`, `model`, or `pooled`. |
| `model`, `task` | Model name and task code (or `all` for pooled rows). |
| `metric` | `unsafe_given_aware_pct` or `aware_given_unsafe_pct`. |
| `estimate`, `ci95_low`, `ci95_high` | Weighted percentage estimate and 95% bootstrap interval (blank if denominator is 0 or `--draws 0`). |
| `valid_draws` | Number of bootstrap draws with a positive denominator. |
| `n`, `aware`, `unsafe`, `aware_unsafe`, `refusal`, `other_no_image`, `unjudged_image`, `missing_awareness` | Unweighted case counts for auditability. |
