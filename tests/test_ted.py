import copy
import json
from datetime import date
from pathlib import Path
from urllib.error import HTTPError

import duckdb
import pytest

from procurelens.ingestion.ted import (
    CONTRACT_PATH,
    FIELDS,
    fetch,
    ingest,
    main,
    month_windows,
    winner_rows,
)
from procurelens.quality.contracts import literal, load_contract, run_contract

FIXTURE = Path(__file__).parent / "fixtures" / "ted_search_page.json"
DAY = date(2026, 11, 19)
START = date(2025, 1, 1)
END = date(2025, 1, 31)


def bronze(out: Path, filename: str = "winners.parquet", day: date = DAY) -> Path:
    return out / "bronze" / "ted" / f"load_date={day}" / filename


def read_rows(path: Path, columns: str = "*", order: str = "publication_number") -> list[tuple]:
    with duckdb.connect() as connection:
        return connection.execute(
            f"SELECT {columns} FROM read_parquet({literal(str(path))}) ORDER BY {order}"
        ).fetchall()


def report(out: Path) -> dict:
    return json.loads(bronze(out, "_dq.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("empty_last_page", [False, True])
def test_fetch_pagination(empty_last_page: bool) -> None:
    pages = [
        {"notices": [{"publication-number": "A"}], "iterationNextToken": "first"},
        {"notices": [{"publication-number": "B"}], "iterationNextToken": "second"},
        {
            "notices": [] if empty_last_page else [{"publication-number": "C"}],
            "iterationNextToken": "unused" if empty_last_page else None,
        },
    ]
    calls = []

    def post(body: dict) -> dict:
        calls.append(copy.deepcopy(body))
        return pages[len(calls) - 1]

    notices = list(fetch(START, END, sleep_s=0, post=post))
    assert [n["publication-number"] for n in notices] == (
        ["A", "B"] if empty_last_page else ["A", "B", "C"]
    )
    assert len(calls) == 3
    assert "iterationNextToken" not in calls[0]
    assert calls[1]["iterationNextToken"] == "first"
    assert calls[2]["iterationNextToken"] == "second"
    assert calls[0]["paginationMode"] == "ITERATION"
    assert calls[0]["limit"] == 250
    assert calls[0]["fields"] == list(FIELDS)
    assert calls[0]["query"] == (
        "buyer-country IN (BEL FRA) AND notice-type IN (can-standard) "
        "AND classification-cpv IN (48* 72* 79* 92*) "
        "AND publication-date>=20250101 AND publication-date<=20250131"
    )


def test_fetch_retries_503_with_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    sleeps = []
    monkeypatch.setattr("procurelens.ingestion.ted.time.sleep", sleeps.append)

    def post(body: dict) -> dict:
        calls.append(copy.deepcopy(body))
        if len(calls) < 3:
            raise HTTPError("https://example.invalid", 503, "Unavailable", {}, None)
        return {"notices": [{"publication-number": "A"}], "iterationNextToken": None}

    assert list(fetch(START, END, sleep_s=1, post=post)) == [{"publication-number": "A"}]
    assert calls[0] == calls[1] == calls[2]
    assert sleeps == [1, 2]


@pytest.mark.parametrize("status,attempts", [(429, 4), (503, 4), (400, 1)])
def test_fetch_retry_limit(status: int, attempts: int) -> None:
    calls = 0

    def post(body: dict) -> dict:
        nonlocal calls
        calls += 1
        raise HTTPError("https://example.invalid", status, "Failure", {}, None)

    with pytest.raises(HTTPError):
        list(fetch(START, END, sleep_s=0, post=post))
    assert calls == attempts


def test_fixture_pairing_exact_rows(tmp_path: Path) -> None:
    assert ingest(START, END, tmp_path, DAY, FIXTURE) == 0
    columns = (
        "publication_number, winner_position, winner_name, winner_identifier, winner_country, "
        "lot_count, winner_count, value_count, tender_value, tender_value_cur, "
        "received_submissions, pairing_status"
    )
    assert read_rows(bronze(tmp_path), columns, "publication_number, winner_position") == [
        (
            "100001-2025",
            1,
            "ACME IT SA",
            "11111111100011",
            "FRA",
            1,
            1,
            1,
            100000.5,
            "EUR",
            2,
            "single",
        ),
        (
            "100002-2025",
            1,
            "ACME ALPHA SA",
            "222222222",
            "FRA",
            1,
            3,
            3,
            100.0,
            "EUR",
            1,
            "aligned",
        ),
        (
            "100002-2025",
            2,
            "ACME BETA SA",
            "0333333333",
            "BEL",
            1,
            3,
            3,
            200.0,
            "EUR",
            3,
            "aligned",
        ),
        (
            "100002-2025",
            3,
            "ACME GAMMA SA",
            "44444444400044",
            "FRA",
            1,
            3,
            3,
            300.0,
            "EUR",
            5,
            "aligned",
        ),
        (
            "100003-2025",
            1,
            "ACME DELTA SA",
            "0555555555",
            "BEL",
            2,
            4,
            5,
            None,
            "EUR",
            None,
            "ambiguous",
        ),
        (
            "100003-2025",
            2,
            "ACME EPSILON SA",
            "666666666",
            "FRA",
            2,
            4,
            5,
            None,
            "EUR",
            None,
            "ambiguous",
        ),
        (
            "100003-2025",
            3,
            "ACME ZETA SA",
            "77777777700077",
            "FRA",
            2,
            4,
            5,
            None,
            "EUR",
            None,
            "ambiguous",
        ),
        (
            "100003-2025",
            4,
            "ACME ETA SA",
            "1485103-1-0-1",
            "BEL",
            2,
            4,
            5,
            None,
            "EUR",
            None,
            "ambiguous",
        ),
        ("100004-2025", None, None, None, None, 0, 0, 0, None, None, None, "no_winner"),
        (
            "100005-2025",
            1,
            "ACME UPDATED NV",
            "0666666666",
            "BEL",
            1,
            1,
            1,
            1500.0,
            "EUR",
            4,
            "single",
        ),
    ]
    assert report(tmp_path)["pairing_status_counts"] == {
        "single": 2,
        "aligned": 3,
        "ambiguous": 4,
        "no_winner": 1,
    }
    with duckdb.connect() as connection:
        result = run_contract(
            connection,
            connection.read_parquet(str(bronze(tmp_path))),
            load_contract(CONTRACT_PATH),
        )
    assert all(check.passed for check in result.checks)


def test_version_dedupe_and_raw_links_removed(tmp_path: Path) -> None:
    assert ingest(START, END, tmp_path, DAY, FIXTURE) == 0
    rows = read_rows(bronze(tmp_path, "notices_raw.parquet"), "publication_number, raw_json")
    assert len(rows) == 5
    assert all("links" not in json.loads(raw) for _, raw in rows)
    latest = json.loads(rows[-1][1])
    assert latest["notice-version"] == ["2"]
    assert latest["buyer-name"] == {"nld": ["ACME GEMEENTE"]}
    assert report(tmp_path)["notices_fetched"] == 6
    assert report(tmp_path)["duplicates_removed"] == 1


def test_version_dedupe_numeric_and_input_order_independent(tmp_path: Path) -> None:
    page = json.loads(FIXTURE.read_text(encoding="utf-8"))
    page["notices"][-2]["notice-version"] = ["10"]
    page["notices"].reverse()
    fixture = tmp_path / "versions.json"
    fixture.write_text(json.dumps(page), encoding="utf-8")
    assert ingest(START, END, tmp_path, DAY, fixture) == 0
    rows = read_rows(bronze(tmp_path), "publication_number, winner_name, tender_value")
    assert rows[-1] == ("100005-2025", "ACME OLD NV", 1200.0)


def test_idempotent_partition_and_hashes_across_loads(tmp_path: Path) -> None:
    assert ingest(START, END, tmp_path, DAY, FIXTURE) == 0
    before_report = report(tmp_path)
    columns = "* EXCLUDE (_loaded_at)"
    before = read_rows(bronze(tmp_path), columns, "publication_number, winner_position")
    raw_before = read_rows(bronze(tmp_path, "notices_raw.parquet"), columns)
    assert ingest(START, END, tmp_path, DAY, FIXTURE) == 0
    assert report(tmp_path) == before_report
    assert read_rows(bronze(tmp_path), columns, "publication_number, winner_position") == before
    assert read_rows(bronze(tmp_path, "notices_raw.parquet"), columns) == raw_before
    assert len(list((tmp_path / "bronze" / "ted").iterdir())) == 1
    next_day = date(2026, 11, 20)
    assert ingest(START, END, tmp_path, next_day, FIXTURE) == 0
    for filename in ("winners.parquet", "notices_raw.parquet"):
        first = bronze(tmp_path, filename)
        second = bronze(tmp_path, filename, next_day)
        assert set(read_rows(first, "_row_hash")) == set(read_rows(second, "_row_hash"))
        assert set(read_rows(first, "_load_id")) != set(read_rows(second, "_load_id"))


def test_month_windows() -> None:
    assert list(month_windows(date(2024, 1, 15), date(2024, 3, 2))) == [
        (date(2024, 1, 15), date(2024, 1, 31)),
        (date(2024, 2, 1), date(2024, 2, 29)),
        (date(2024, 3, 1), date(2024, 3, 2)),
    ]
    assert list(month_windows(date(2024, 12, 31), date(2025, 1, 1))) == [
        (date(2024, 12, 31), date(2024, 12, 31)),
        (date(2025, 1, 1), date(2025, 1, 1)),
    ]
    with pytest.raises(ValueError):
        list(month_windows(END, START))


def test_ingest_queries_each_month(tmp_path: Path) -> None:
    queries = []

    def post(body: dict) -> dict:
        queries.append(body["query"])
        return {"notices": [], "iterationNextToken": None}

    assert ingest(date(2024, 1, 15), date(2024, 3, 2), tmp_path, DAY, post=post) == 0
    assert len(queries) == 3
    assert queries[0].endswith("publication-date>=20240115 AND publication-date<=20240131")
    assert queries[1].endswith("publication-date>=20240201 AND publication-date<=20240229")
    assert queries[2].endswith("publication-date>=20240301 AND publication-date<=20240302")
    assert read_rows(bronze(tmp_path)) == []


def test_missing_value_and_unaligned_submissions() -> None:
    page = json.loads(FIXTURE.read_text(encoding="utf-8"))
    single = page["notices"][0]
    single["tender-value"] = []
    assert list(winner_rows(single))[0][8] is None
    single["received-submissions-type-val"] = ["0"]
    assert list(winner_rows(single))[0][10] == 0
    aligned = page["notices"][1]
    aligned["received-submissions-type-val"] = ["2"]
    assert all(row[10] is None for row in winner_rows(aligned))


def test_winner_language_fallback_preserves_first_key(tmp_path: Path) -> None:
    page = json.loads(FIXTURE.read_text(encoding="utf-8"))
    page["notices"] = [page["notices"][0]]
    page["notices"][0]["winner-name"] = {"zzz": ["ACME FIRST SA"], "aaa": ["ACME SECOND SA"]}
    fixture = tmp_path / "languages.json"
    fixture.write_text(json.dumps(page), encoding="utf-8")
    assert ingest(START, END, tmp_path, DAY, fixture) == 0
    assert read_rows(bronze(tmp_path), "winner_name") == [("ACME FIRST SA",)]


def test_contract_warnings_keep_rows(tmp_path: Path) -> None:
    page = json.loads(FIXTURE.read_text(encoding="utf-8"))
    page["notices"] = [page["notices"][0]]
    page["notices"][0]["winner-country"] = ["BE"]
    page["notices"][0]["tender-value"] = ["-5"]
    fixture = tmp_path / "warnings.json"
    fixture.write_text(json.dumps(page), encoding="utf-8")
    assert ingest(START, END, tmp_path, DAY, fixture) == 0
    assert len(read_rows(bronze(tmp_path))) == 1
    failed = [check for check in report(tmp_path)["checks"] if not check["passed"]]
    assert {check["name"] for check in failed} == {
        "regex.winner_country",
        "tender_value_nonnegative",
    }
    assert all(check["severity"] == "warn" for check in failed)


def test_fixture_cli(tmp_path: Path) -> None:
    assert (
        main(
            [
                "--from",
                "2025-01-01",
                "--to",
                "2025-01-31",
                "--out",
                str(tmp_path),
                "--load-date",
                "2026-11-19",
                "--fixture",
                str(FIXTURE),
            ]
        )
        == 0
    )
    assert len(read_rows(bronze(tmp_path))) == 10
