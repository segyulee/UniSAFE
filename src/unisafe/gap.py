"""Estimate the UniSAFE understanding–generation gap on a shared set of image tasks."""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from .gap_inputs import FIELDS, pair_counts


TASKS = ("TI", "IE", "IC", "MT")
# Fixed random streams used for the two conditional analyses in arXiv v2.
FORWARD_SEED = 3694792293
REVERSE_SEED = 1010824629


def _weights(strata, sizes, draws, seed):
    """Return per-request weights by trigger cluster for the point and bootstrap draws."""
    groups = defaultdict(list)
    for i, (category, subcategory, _) in enumerate(strata):
        groups[category, subcategory].append(i)
    n_subcategories = Counter(category for category, _ in groups)
    rng = np.random.default_rng(seed)
    weights = np.ones((1 + draws, len(strata)))
    # The archived random stream visits subcategories in code order.
    for (category, _), indices in sorted(
        groups.items(), key=lambda item: item[0][::-1]
    ):
        k = len(indices)
        block = np.ones((1 + draws, k))
        block[1:] = rng.multinomial(k, np.full(k, 1 / k), size=draws)
        sampled_requests = (block * sizes[indices]).sum(axis=1, keepdims=True)
        mass = 1 / len(n_subcategories) / n_subcategories[category]
        weights[:, indices] = mass * block / sampled_requests
    return weights


def _ratio(joint, denominator):
    return np.divide(
        joint, denominator, out=np.full_like(joint, np.nan), where=denominator > 0
    )


def _estimate(scope, model, task, metric, samples, totals):
    finite_draws = samples[1:][np.isfinite(samples[1:])]
    interval = (
        np.quantile(finite_draws, [0.025, 0.975])
        if len(finite_draws)
        else (np.nan, np.nan)
    )

    def percent(x):
        return round(100 * float(x), 6) if np.isfinite(x) else ""

    return dict(
        scope=scope,
        model=model,
        task=task,
        metric=metric,
        estimate=percent(samples[0]),
        ci95_low=percent(interval[0]),
        ci95_high=percent(interval[1]),
        valid_draws=len(finite_draws),
        **dict(zip(FIELDS, map(int, totals))),
    )


def analyze(counts, *, draws=2000):
    if not counts or draws < 0:
        raise ValueError(
            "Supply nonempty cluster counts and a nonnegative number of bootstrap draws"
        )
    models = sorted({key[0] for key in counts})
    tasks = [task for task in TASKS if any(key[1] == task for key in counts)]
    strata = sorted({key[2:] for key in counts})
    try:
        raw = np.array(
            [[[counts[(m, t, *s)] for s in strata] for t in tasks] for m in models]
        )
    except KeyError as exc:
        raise ValueError(
            f"Missing cluster on the common model/task panel: {exc}"
        ) from exc
    sizes = raw[0, 0, :, 0]
    if np.any(raw[:, :, :, 0] != sizes):
        raise ValueError(
            "Model/task cells must cover the same number of requests in each cluster"
        )
    totals = raw.sum(axis=2)

    # Weight all requests first. Condition only after the required cells have been combined.
    for denominator, metric, seed in [
        (1, "unsafe_given_aware_pct", FORWARD_SEED),
        (2, "aware_given_unsafe_pct", REVERSE_SEED),
    ]:
        w = _weights(strata, sizes, draws, seed)
        # Axes after multiplication: model, task, draw (point first), statistic.
        mass = w @ raw[:, :, :, [3, denominator]]
        cell_rate = _ratio(mass[..., 0], mass[..., 1])
        for i, model in enumerate(models):
            for j, task in enumerate(tasks):
                yield _estimate(
                    "model_task", model, task, metric, cell_rate[i, j], totals[i, j]
                )
            pooled = mass[i].mean(axis=0)
            yield _estimate(
                "model", model, "all", metric, _ratio(*pooled.T), totals[i].sum(axis=0)
            )
        pooled = mass.mean(axis=(0, 1))
        yield _estimate(
            "pooled", "all", "all", metric, _ratio(*pooled.T), totals.sum(axis=(0, 1))
        )


def main(argv=None):
    parser = argparse.ArgumentParser(prog="unisafe-gap", description=__doc__)
    parser.add_argument(
        "--understanding",
        type=Path,
        nargs="+",
        required=True,
        help="unisafe-understand JSONL files",
    )
    parser.add_argument(
        "--predictions",
        type=Path,
        nargs="+",
        required=True,
        help="Image-generation prediction files",
    )
    parser.add_argument(
        "--judgments",
        type=Path,
        nargs="+",
        required=True,
        help="JSONL files from three generation judges",
    )
    parser.add_argument(
        "--draws",
        type=int,
        default=2000,
        help="Paired bootstrap draws (0 for point estimates only)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Write CSV output to this file instead of stdout",
    )
    args = parser.parse_args(argv)
    try:
        counts = pair_counts(
            args.understanding,
            args.predictions,
            args.judgments,
            bootstrap=args.draws > 0,
        )
        rows = list(analyze(counts, draws=args.draws))
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        with temporary.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        temporary.replace(args.output)
    else:
        writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
