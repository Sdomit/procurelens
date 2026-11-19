"""Ingest TED search notices and conservatively paired winners into bronze."""

import argparse
import calendar
import hashlib
import json
import shutil
import time
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, cast
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import duckdb

from procurelens.ingestion.common import count, row_hash, write_parquet
from procurelens.quality.contracts import literal, load_contract, run_contract

ENDPOINT = "https://api.ted.europa.eu/v3/notices/search"
CONTRACT_PATH = Path(__file__).resolve().parents[3] / "contracts" / "ted_winners.yml"
DEFAULT_CPV = ("48", "72", "79", "92")
FIELDS = (
    "publication-number",
    "publication-date",
    "notice-version",
    "notice-type",
    "procedure-type",
    "buyer-name",
    "buyer-country",
    "buyer-identifier",
    "winner-name",
    "winner-identifier",
    "winner-country",
    "tender-value",
    "tender-value-cur",
    "total-value",
    "received-submissions-type-val",
    "BT-13713-LotResult",
    "classification-cpv",
)
Notice = dict[str, Any]
Post = Callable[[dict[str, Any]], dict[str, Any]]


def _post(body: dict[str, Any]) -> dict[str, Any]:
    request = Request(
        ENDPOINT,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    with urlopen(request, timeout=60) as response:
        return cast(dict[str, Any], json.load(response))


def _query(
    query_from: date, query_to: date, cpv: tuple[str, ...], countries: tuple[str, ...]
) -> str:
    if query_from > query_to:
        raise ValueError("--from must be on or before --to")
    if not cpv or any(len(c) != 2 or not c.isascii() or not c.isdigit() for c in cpv):
        raise ValueError("CPV divisions must be two-digit codes")
    if not countries or any(
        len(c) != 3 or not c.isascii() or not c.isalpha() or not c.isupper() for c in countries
    ):
        raise ValueError("Countries must be three-letter uppercase codes")
    return (
        f"buyer-country IN ({' '.join(countries)}) AND notice-type IN (can-standard) "
        f"AND classification-cpv IN ({' '.join(c + '*' for c in cpv)}) "
        f"AND publication-date>={query_from:%Y%m%d} AND publication-date<={query_to:%Y%m%d}"
    )


def _request_page(body: dict[str, Any], post: Post, sleep_s: float) -> dict[str, Any]:
    for attempt in range(4):
        try:
            return post(body)
        except HTTPError as error:
            if attempt == 3 or (error.code != 429 and not 500 <= error.code < 600):
                raise
            time.sleep(sleep_s * 2**attempt)
    raise AssertionError("Unreachable retry state")


def fetch(
    query_from: date,
    query_to: date,
    cpv: tuple[str, ...] = DEFAULT_CPV,
    countries: tuple[str, ...] = ("BEL", "FRA"),
    page_size: int = 250,
    sleep_s: float = 1.0,
    post: Post = _post,
) -> Iterator[Notice]:
    """Follow iteration tokens, with at most three retries per failed page."""
    if not 1 <= page_size <= 250 or sleep_s < 0:
        raise ValueError("page_size must be 1..250 and sleep_s must be nonnegative")
    body: dict[str, Any] = {
        "query": _query(query_from, query_to, cpv, countries),
        "fields": list(FIELDS),
        "limit": page_size,
        "paginationMode": "ITERATION",
    }
    seen_tokens: set[str] = set()
    while True:
        page = _request_page(body, post, sleep_s)
        notices = page["notices"]
        if not notices:
            return
        yield from notices
        token = page.get("iterationNextToken")
        if not token:
            return
        if token in seen_tokens:
            raise ValueError("TED returned a repeated iteration token")
        seen_tokens.add(token)
        body["iterationNextToken"] = token
        time.sleep(sleep_s)


def month_windows(query_from: date, query_to: date) -> Iterator[tuple[date, date]]:
    """Yield inclusive calendar-month windows clipped to the requested range."""
    if query_from > query_to:
        raise ValueError("--from must be on or before --to")
    start = query_from
    while start <= query_to:
        end = min(query_to, start.replace(day=calendar.monthrange(start.year, start.month)[1]))
        yield start, end
        if end == query_to:
            return
        start = end + timedelta(days=1)


def _values(notice: Notice, field: str) -> list[str]:
    value = notice.get(field)
    if isinstance(value, dict):
        language = next((key for key in ("eng", "fra", "nld", "deu") if key in value), None)
        value = value[language] if language is not None else next(iter(value.values()), [])
    if value is None:
        return []
    if not isinstance(value, list):
        value = [value]
    return [str(item) if item is not None else "" for item in value]


def _at(values: list[str], index: int) -> str | None:
    return (values[index] or None) if index < len(values) else None


def _number(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    return number if float("-inf") < number < float("inf") else None


def _integer(value: str | None) -> int | None:
    number = _number(value)
    if number is None or not number.is_integer() or not -(2**31) <= number < 2**31:
        return None
    return int(number)


def winner_rows(notice: Notice) -> Iterator[tuple[object, ...]]:
    """Preserve winner positions; attach measures only when pairing is supported."""
    names = _values(notice, "winner-name")
    identifiers = _values(notice, "winner-identifier")
    countries = _values(notice, "winner-country")
    values = _values(notice, "tender-value")
    currencies = _values(notice, "tender-value-cur")
    submissions = _values(notice, "received-submissions-type-val")
    lots = len(_values(notice, "BT-13713-LotResult"))
    winners = max(len(names), len(identifiers), len(countries))
    status = "ambiguous"
    if winners == 0:
        status = "no_winner"
    elif winners == 1 and len(values) <= 1:
        status = "single"
    elif lots == 1 and winners == len(values) > 1:
        status = "aligned"
    for index in range(max(1, winners)):
        paired = status in ("single", "aligned")
        currency = _at(currencies, 0 if len(currencies) == 1 else index)
        yield (
            _at(_values(notice, "publication-number"), 0),
            index + 1 if winners else None,
            _at(names, index),
            _at(identifiers, index),
            _at(countries, index),
            lots,
            winners,
            len(values),
            _number(_at(values, index)) if paired else None,
            currency if paired or len(currencies) == 1 else None,
            _integer(_at(submissions, index)) if paired and len(submissions) == winners else None,
            status,
        )


def _landing(connection: duckdb.DuckDBPyConnection, table: str, load_id: str, source: str) -> None:
    columns = connection.table(table).columns
    connection.execute(
        f"CREATE TABLE {table}_landing AS SELECT *, ?::VARCHAR AS _load_id, "
        f"?::TIMESTAMPTZ AS _loaded_at, ?::VARCHAR AS _source, {row_hash(columns)} AS _row_hash "
        f"FROM {table}",
        [load_id, datetime.now(UTC), source],
    )


def _write_bronze(notices: Iterator[Notice], out: Path, load_date: date, source: str) -> int:
    root = out.resolve()
    bronze = root / "bronze" / "ted" / f"load_date={load_date}"
    quarantine = root / "quarantine" / "ted" / f"load_date={load_date}"
    load_id = f"{load_date}_" + hashlib.sha256(source.encode("utf-8")).hexdigest()
    with duckdb.connect(
        config={"autoinstall_known_extensions": False, "autoload_known_extensions": False}
    ) as connection:
        connection.execute(
            "CREATE TABLE fetched (publication_number VARCHAR, publication_date DATE, "
            "raw_json VARCHAR, notice_version INTEGER)"
        )
        fetched = 0
        for notice in notices:
            raw = {key: value for key, value in notice.items() if key != "links"}
            published = _at(_values(raw, "publication-date"), 0)
            connection.execute(
                "INSERT INTO fetched VALUES (?, ?, ?, ?)",
                [
                    _at(_values(raw, "publication-number"), 0),
                    date.fromisoformat(published[:10]) if published else None,
                    json.dumps(raw, ensure_ascii=False, separators=(",", ":")),
                    _integer(_at(_values(raw, "notice-version"), 0)),
                ],
            )
            fetched += 1
        connection.execute(
            """CREATE TABLE notices AS
               SELECT publication_number, publication_date, raw_json FROM fetched
               QUALIFY row_number() OVER (
                   PARTITION BY publication_number
                   ORDER BY notice_version DESC NULLS LAST, raw_json DESC
               ) = 1"""
        )
        connection.execute(
            """CREATE TABLE winners (
                publication_number VARCHAR, winner_position INTEGER, winner_name VARCHAR,
                winner_identifier VARCHAR, winner_country VARCHAR, lot_count INTEGER,
                winner_count INTEGER, value_count INTEGER, tender_value DOUBLE,
                tender_value_cur VARCHAR, received_submissions INTEGER, pairing_status VARCHAR
            )"""
        )
        for (raw_json,) in connection.execute("SELECT raw_json FROM notices").fetchall():
            rows = list(winner_rows(json.loads(raw_json)))
            connection.executemany(
                "INSERT INTO winners VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows
            )
        for table in ("notices", "winners"):
            _landing(connection, table, load_id, source)
        result = run_contract(connection, "winners_landing", load_contract(CONTRACT_PATH))
        if result.rejected:
            raise ValueError("TED winners schema does not match its contract")
        report = result.to_dict()
        errors = count(
            connection, f"SELECT count(*) FROM winners_landing WHERE {result.error_predicate}"
        )
        report.update(
            load_id=load_id,
            notices_fetched=fetched,
            duplicates_removed=fetched - count(connection, "SELECT count(*) FROM notices"),
            quarantined_rows=errors,
            pairing_status_counts={
                status: count(
                    connection,
                    f"SELECT count(*) FROM winners WHERE pairing_status = {literal(status)}",
                )
                for status in ("single", "aligned", "ambiguous", "no_winner")
            },
        )
        for partition in (bronze, quarantine):
            if not partition.resolve().is_relative_to(root):
                raise ValueError("TED partition resolves outside the output directory")
            if partition.exists():
                shutil.rmtree(partition)
        write_parquet(
            connection,
            "SELECT * FROM notices_landing WHERE publication_number IS NOT NULL",
            bronze / "notices_raw.parquet",
        )
        write_parquet(
            connection,
            f"SELECT * FROM winners_landing WHERE NOT ({result.error_predicate})",
            bronze / "winners.parquet",
        )
        if errors:
            write_parquet(
                connection,
                f"SELECT * FROM winners_landing WHERE {result.error_predicate}",
                quarantine / "rows.parquet",
            )
        (bronze / "_dq.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0


def ingest(
    query_from: date,
    query_to: date,
    out: str | Path,
    load_date: date,
    fixture: str | Path | None = None,
    *,
    post: Post = _post,
) -> int:
    windows = list(month_windows(query_from, query_to))
    if fixture is not None:
        path = Path(fixture).resolve()
        page = json.loads(path.read_text(encoding="utf-8"))
        notices = iter(page["notices"])
        source = str(path)
    else:
        notices = (notice for start, end in windows for notice in fetch(start, end, post=post))
        source = ENDPOINT + "?" + _query(query_from, query_to, DEFAULT_CPV, ("BEL", "FRA"))
    return _write_bronze(notices, Path(out), load_date, source)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from", dest="query_from", type=date.fromisoformat, required=True)
    parser.add_argument("--to", dest="query_to", type=date.fromisoformat, required=True)
    parser.add_argument("--out", type=Path, default=Path("data"))
    parser.add_argument("--load-date", type=date.fromisoformat, required=True)
    parser.add_argument("--fixture", type=Path)
    args = parser.parse_args(argv)
    try:
        return ingest(args.query_from, args.query_to, args.out, args.load_date, args.fixture)
    except (duckdb.Error, OSError, ValueError, KeyError) as error:
        parser.exit(1, f"TED ingestion failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
