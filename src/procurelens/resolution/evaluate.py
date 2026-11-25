"""Sample supplier pairs for private labelling and publish aggregate evaluation metrics."""

import argparse
import csv
import hashlib
import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb

BANDS = ((0.80, 0.90), (0.90, 0.95), (0.95, 0.97), (0.97, 1.00))
BAND_NAMES = ("[0.80,0.90)", "[0.90,0.95)", "[0.95,0.97)", "[0.97,1.00]")
FIELDS = (
    "pair_id", "source_key", "candidate_key", "source_name", "candidate_name",
    "score", "band", "label", "labeller",
)


@dataclass(frozen=True)
class Pair:
    source_key: str
    candidate_key: str
    source_name: str
    candidate_name: str
    score: float


def _band(score: float) -> int:
    for index, (lower, upper) in enumerate(BANDS):
        if lower <= score < upper or (index == 3 and score == upper):
            return index
    raise ValueError("Pair score must be between 0.80 and 1.00")


def _allocations(counts: list[int], n: int) -> list[int]:
    """Balance bands, redistributing shortages in proportion to remaining capacity."""
    n = min(n, sum(counts))
    quotas = [min(count, n // 4 + (i < n % 4)) for i, count in enumerate(counts)]
    remaining = n - sum(quotas)
    capacity = [count - quota for count, quota in zip(counts, quotas, strict=True)]
    if remaining:
        shares = [remaining * count / sum(capacity) for count in capacity]
        additions = [math.floor(share) for share in shares]
        for index in sorted(range(4), key=lambda i: (-(shares[i] - additions[i]), i)):
            if sum(additions) == remaining:
                break
            if additions[index] < capacity[index]:
                additions[index] += 1
        quotas = [q + a for q, a in zip(quotas, additions, strict=True)]
    return quotas


def sample(
    connection: duckdb.DuckDBPyConnection, out: Path, n: int = 200, seed: int = 42
) -> int:
    """Write a reproducible, stratified rank-one sample; names stay in the private CSV."""
    if n < 0:
        raise ValueError("n must be nonnegative")
    rows = connection.execute(
        "SELECT source_key, candidate_key, source_name, candidate_name, score "
        "FROM int_supplier_match_candidates WHERE rank = 1 AND score >= 0.80 AND score <= 1.0 "
        "ORDER BY source_key, candidate_key"
    ).fetchall()
    groups: list[list[Pair]] = [[] for _ in BANDS]
    for row in rows:
        pair = Pair(str(row[0]), str(row[1]), str(row[2]), str(row[3]), float(row[4]))
        groups[_band(pair.score)].append(pair)
    quotas = _allocations([len(group) for group in groups], n)
    rng = random.Random(seed)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(FIELDS)
        for index, (group, quota) in enumerate(zip(groups, quotas, strict=True)):
            for pair in rng.sample(group, quota):
                pair_id = hashlib.md5(
                    (pair.source_key + pair.candidate_key).encode("utf-8"), usedforsecurity=False
                ).hexdigest()
                writer.writerow((
                    pair_id, pair.source_key, pair.candidate_key, pair.source_name,
                    pair.candidate_name, pair.score, BAND_NAMES[index], "", "",
                ))
    return sum(quotas)


def _read_labels(path: Path) -> tuple[list[tuple[float, bool]], dict[str, int]]:
    labels: list[tuple[float, bool]] = []
    ignored = {"blank": 0, "unsure": 0}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not {"score", "label"}.issubset(reader.fieldnames or []):
            raise ValueError("Labels CSV requires score and label columns")
        for row in reader:
            label = (row["label"] or "").strip()
            if label in ("", "unsure"):
                ignored["blank" if not label else "unsure"] += 1
                continue
            if label not in ("match", "non_match"):
                raise ValueError("Labels must be match, non_match, unsure or blank")
            value = float(row["score"])
            _band(value)
            labels.append((value, label == "match"))
    return labels, ignored


def _metrics(labels: list[tuple[float, bool]], threshold: float) -> dict[str, float | int | None]:
    predicted = sum(value >= threshold for value, _ in labels)
    positives = sum(match for _, match in labels)
    true_positives = sum(value >= threshold and match for value, match in labels)
    return {
        "threshold": threshold,
        "precision": true_positives / predicted if predicted else None,
        "recall": true_positives / positives if positives else None,
        "f1": 2 * true_positives / (predicted + positives) if predicted + positives else None,
        "n": len(labels),
        "predicted_matches": predicted,
        "true_positives": true_positives,
    }


def score(labels_path: Path, out: Path) -> dict[str, Any]:
    """Publish only pair counts and metrics, never supplier names, keys or labellers."""
    labels, ignored = _read_labels(labels_path)
    thresholds = [_metrics(labels, value / 100) for value in range(80, 100)]
    bands = []
    for index, name in enumerate(BAND_NAMES):
        subset = [match for value, match in labels if _band(value) == index]
        bands.append({
            "band": name, "n": len(subset),
            "precision": sum(subset) / len(subset) if subset else None,
        })
    result: dict[str, Any] = {
        "total_pairs": len(labels) + sum(ignored.values()),
        "labelled_pairs": len(labels), "labelled_matches": sum(match for _, match in labels),
        "ignored": ignored, "thresholds": thresholds, "bands": bands,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("threshold  precision  recall     f1       n")
    for metric in thresholds:
        cells = [
            "     n/a" if metric[key] is None else f"{metric[key]:8.3f}"
            for key in ("precision", "recall", "f1")
        ]
        print(f"{metric['threshold']:.2f}       {'  '.join(cells)}  {metric['n']}")
    print(f"Ignored: {ignored['blank']} blank, {ignored['unsure']} unsure")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    sample_parser = commands.add_parser("sample")
    sample_parser.add_argument("--db", type=Path, default=Path("data/procurelens.duckdb"))
    sample_parser.add_argument("--out", type=Path, required=True)
    sample_parser.add_argument("--n", type=int, default=200)
    sample_parser.add_argument("--seed", type=int, default=42)
    score_parser = commands.add_parser("score")
    score_parser.add_argument("--labels", type=Path, required=True)
    score_parser.add_argument(
        "--out", type=Path, default=Path("docs/eval/supplier_matching_metrics.json")
    )
    args = parser.parse_args(argv)
    try:
        if args.command == "sample":
            with duckdb.connect(str(args.db), read_only=True) as connection:
                count = sample(connection, args.out, args.n, args.seed)
            print(f"Wrote {count} pairs")
        else:
            score(args.labels, args.out)
    except (duckdb.Error, OSError, ValueError) as error:
        parser.exit(1, f"Supplier evaluation failed: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
