import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

import duckdb
import pytest

from procurelens.resolution.evaluate import BAND_NAMES, FIELDS, main, sample, score


def candidates(connection: duckdb.DuckDBPyConnection, counts: list[int]) -> None:
    connection.execute(
        "CREATE TABLE int_supplier_match_candidates (source_key VARCHAR, candidate_key VARCHAR, "
        "source_name VARCHAR, candidate_name VARCHAR, score DOUBLE, rank INTEGER)"
    )
    for band, (count, value) in enumerate(zip(counts, (0.80, 0.90, 0.95, 0.97), strict=True)):
        for index in range(count):
            connection.execute(
                "INSERT INTO int_supplier_match_candidates VALUES (?, ?, ?, ?, ?, 1)",
                [f"NAME:{band}:{index}", f"FR:{index}", "Private source", "Private target", value],
            )
    connection.execute(
        "INSERT INTO int_supplier_match_candidates VALUES ('ignored', 'FR:0', 'x', 'y', 1.0, 2)"
    )


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_sample_balances_bands_and_is_reproducible(tmp_path: Path) -> None:
    out = tmp_path / "labels" / "pairs.csv"
    with duckdb.connect() as connection:
        candidates(connection, [60, 60, 60, 60])
        assert sample(connection, out) == 200
        original = out.read_bytes()
        assert sample(connection, out) == 200
        assert out.read_bytes() == original
        sample(connection, out, seed=43)
        assert out.read_bytes() != original
    rows = read_csv(out)
    assert list(rows[0]) == list(FIELDS)
    assert Counter(row["band"] for row in rows) == dict.fromkeys(BAND_NAMES, 50)
    assert len({row["pair_id"] for row in rows}) == 200
    assert all(row["label"] == row["labeller"] == "" for row in rows)
    first = rows[0]
    assert first["pair_id"] == hashlib.md5(
        (first["source_key"] + first["candidate_key"]).encode(), usedforsecurity=False
    ).hexdigest()


@pytest.mark.parametrize("n, expected", [(200, [5, 10, 15, 20]), (20, [2, 6, 6, 6])])
def test_sample_small_bands(tmp_path: Path, n: int, expected: list[int]) -> None:
    counts = [5, 10, 15, 20] if n == 200 else [2, 10, 10, 10]
    out = tmp_path / "pairs.csv"
    with duckdb.connect() as connection:
        candidates(connection, counts)
        assert sample(connection, out, n=n) == sum(expected)
    actual = Counter(row["band"] for row in read_csv(out))
    assert [actual[band] for band in BAND_NAMES] == expected


def write_labels(path: Path, rows: list[tuple[float, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for index, (value, label) in enumerate(rows):
            writer.writerow({
                "pair_id": index, "source_key": "NAME:PRIVATE", "candidate_key": "FR:PRIVATE",
                "source_name": "Sensitive Person", "candidate_name": "Other Person",
                "score": value, "label": label, "labeller": "Private Reviewer",
            })


def test_score_metrics_and_private_json(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    labels = tmp_path / "labels.csv"
    write_labels(labels, [
        (0.99, "match"), (0.96, "non_match"), (0.92, "match"), (0.85, "non_match"),
        (1.0, "unsure"), (0.91, ""),
    ])
    out = tmp_path / "eval" / "metrics.json"
    result = score(labels, out)
    assert result["ignored"] == {"blank": 1, "unsure": 1}
    assert result["total_pairs"] == 6
    assert result["labelled_pairs"] == 4
    thresholds = {item["threshold"]: item for item in result["thresholds"]}
    assert len(thresholds) == 20
    assert thresholds[0.90]["precision"] == pytest.approx(2 / 3)
    assert thresholds[0.90]["recall"] == 1
    assert thresholds[0.90]["f1"] == pytest.approx(0.8)
    assert thresholds[0.95]["precision"] == pytest.approx(0.5)
    assert thresholds[0.95]["recall"] == pytest.approx(0.5)
    assert thresholds[0.95]["f1"] == pytest.approx(0.5)
    assert thresholds[0.97]["precision"] == 1
    assert thresholds[0.97]["recall"] == pytest.approx(0.5)
    assert thresholds[0.97]["f1"] == pytest.approx(2 / 3)
    assert all(item["n"] == 4 for item in thresholds.values())
    assert [item["precision"] for item in result["bands"]] == [0, 1, 0, 1]
    encoded = out.read_text(encoding="utf-8")
    assert json.loads(encoded) == result
    printed = capsys.readouterr().out
    for private in ("Sensitive", "Person", "NAME:", "FR:", "Reviewer", "source_key", "pair_id"):
        assert private not in encoded
        assert private not in printed


def test_empty_sample_and_unlabelled_metrics(tmp_path: Path) -> None:
    out = tmp_path / "pairs.csv"
    with duckdb.connect() as connection:
        candidates(connection, [0, 0, 0, 0])
        assert sample(connection, out) == 0
    assert read_csv(out) == []
    metrics = score(out, tmp_path / "metrics.json")
    assert metrics["labelled_pairs"] == 0
    assert all(item["precision"] is None for item in metrics["thresholds"])
    assert all(item["recall"] is None for item in metrics["thresholds"])
    assert all(item["f1"] is None for item in metrics["thresholds"])


def test_evaluation_cli(tmp_path: Path) -> None:
    database = tmp_path / "candidates.duckdb"
    out = tmp_path / "pairs.csv"
    with duckdb.connect(str(database)) as connection:
        candidates(connection, [1, 1, 1, 1])
    assert main(["sample", "--db", str(database), "--out", str(out), "--n", "4"]) == 0
    assert len(read_csv(out)) == 4
    assert main([
        "score", "--labels", str(out), "--out", str(tmp_path / "metrics.json"),
    ]) == 0
