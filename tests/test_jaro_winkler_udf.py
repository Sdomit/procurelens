import re
from collections.abc import Callable
from pathlib import Path
from textwrap import indent
from typing import Any, cast

import duckdb
import pytest

PAIRS: list[tuple[str | None, str | None]] = [
    (None, None),
    (None, "ACME"),
    ("ACME", None),
    ("", ""),
    ("", "A"),
    ("A", ""),
    ("A", "A"),
    ("A", "B"),
    ("A", "AA"),
    ("AB", "BA"),
    ("AB", "AB"),
    ("ABC", "ACB"),
    ("ABCDE", "BCADE"),
    ("MARTHA", "MARHTA"),
    ("DIXON", "DICKSONX"),
    ("JELLYFISH", "SMELLYFISH"),
    ("DUCK", "DUCKDB"),
    ("ACME", "ACME"),
    ("ACME", "ACNE"),
    ("ACME", "ZZZZ"),
    ("ACME SERVICES", "ACME SERVICE"),
    ("ACME SERVICES", "ACME SERVCIES"),
    ("ALPHA TECH", "ALPHA TECHNOLOGY"),
    ("SOCIETE DEMO", "SOCIETE DEMO"),
    ("SOCIETE DEMO", "SOCIETE DE MO"),
    ("ELECTRICITE DE FRANCE", "ELECTRICITE FRANCE"),
    ("COMPAGNIE GENERALE DES EAUX", "COMPAGNIE GENERALE DES EAU"),
    ("DEMO CONSTRUCTION ET SERVICES", "DEMO CONSTRUCTIONS ET SERVICES"),
    ("INTERNATIONAL BUSINESS MACHINES FRANCE", "INTERNATIONAL BUSINESS MACHINES BELGIUM"),
    ("PROCUREMENT TECHNOLOGY AND CONSULTING EUROPE", "PROCUREMENT TECHNOLOGY CONSULTING EUROPE"),
    ("AAAA", "AAAAAA"),
    ("ABABAB", "BABABA"),
    ("AAABBB", "BBBAAA"),
    ("ABCDEF", "ABCFDE"),
    ("ABCDEF", "FEDCBA"),
    ("ABCDX", "ABCDY"),
    ("ABCX", "ABCY"),
    ("ABXX", "ABYY"),
    ("AXXX", "AYYY"),
    ("X" * 100 + " SERVICES", "X" * 100 + " SERVICE"),
    ("123456789", "123465789"),
    (" SERVICE PUBLIC ", "SERVICE PUBLIC"),
]


@pytest.fixture(scope="module")
def udf() -> Callable[[str | None, str | None], float | None]:
    macro = (
        Path(__file__).resolve().parents[1] / "dbt" / "macros" / "jaro_winkler_udf.sql"
    ).read_text(encoding="utf-8")
    match = re.search(
        r"{% macro jaro_winkler_python_body\(\) -%}\n(.*?)\n{%- endmacro %}", macro, re.DOTALL
    )
    assert match is not None
    namespace: dict[str, Any] = {}
    exec("def similarity(a, b):\n" + indent(match[1], "    "), namespace)
    return cast(Callable[[str | None, str | None], float | None], namespace["similarity"])


@pytest.mark.parametrize(("a", "b"), PAIRS)
def test_python_udf_matches_duckdb(
    udf: Callable[[str | None, str | None], float | None], a: str | None, b: str | None
) -> None:
    with duckdb.connect() as connection:
        row = connection.execute("select jaro_winkler_similarity(?, ?)", [a, b]).fetchone()
    assert row is not None
    expected = row[0]
    actual = udf(a, b)
    reverse = udf(b, a)
    if expected is None:
        assert actual is None and reverse is None
    else:
        assert actual is not None and reverse is not None
        assert abs(actual - expected) <= 1e-12
        assert abs(reverse - expected) <= 1e-12
