from pathlib import Path

from procurelens.quality.contracts import Contract as LegacyContract
from procurelens.quality.contracts import load_contract as legacy_load_contract
from procurelens.quality.expectations import Contract, expectations, load_contract

CONTRACTS = Path(__file__).resolve().parents[1] / "contracts"


def test_decp_expectation_names_and_severities() -> None:
    checks = expectations(load_contract(CONTRACTS / "decp.yml"))
    assert set(checks) == {"error", "warn"}
    assert set(checks["error"]) == {"required.uid", "required.dateNotification"}
    assert set(checks["warn"]) == {
        "accepted_values.titulaire_typeIdentifiant",
        "regex.codeCPV",
        "titulaire_siret_format",
    }
    assert checks["error"]["required.uid"] == "`uid` IS NOT NULL"
    assert checks["error"]["required.dateNotification"] == "`dateNotification` IS NOT NULL"
    assert "`titulaire_typeIdentifiant` IS NULL OR" in checks["warn"][
        "accepted_values.titulaire_typeIdentifiant"
    ]
    assert "`codeCPV` IS NULL OR `codeCPV` RLIKE" in checks["warn"]["regex.codeCPV"]
    rule = checks["warn"]["titulaire_siret_format"]
    assert "`titulaire_typeIdentifiant` = 'SIRET'" in rule
    assert "`titulaire_id` RLIKE" in rule
    assert "regexp_full_match" not in rule
    assert "NOT COALESCE" in rule and "OR COALESCE" in rule


def test_ted_winners_expectation_names_and_severities() -> None:
    checks = expectations(load_contract(CONTRACTS / "ted_winners.yml"))
    assert set(checks["error"]) == {
        "required.publication_number",
        "required.pairing_status",
        "accepted_values.pairing_status",
    }
    assert set(checks["warn"]) == {"regex.winner_country", "tender_value_nonnegative"}
    assert "`pairing_status` IS NOT NULL AND" in checks["error"]["accepted_values.pairing_status"]
    assert "'single', 'aligned', 'ambiguous', 'no_winner'" in checks["error"][
        "accepted_values.pairing_status"
    ]
    assert "`winner_country` RLIKE '^(?:^[A-Z]{3}$)$'" in checks["warn"]["regex.winner_country"]
    assert checks["warn"]["tender_value_nonnegative"] == (
        "(NOT COALESCE((`tender_value` IS NOT NULL), FALSE) "
        "OR COALESCE((`tender_value` >= 0), FALSE))"
    )


def test_quoted_names_literals_and_empty_accepted_values() -> None:
    contract: Contract = {
        "name": "quoting",
        "fields": [
            {"name": "a`b", "type": "VARCHAR", "required": True, "accepted_values": ["O'Brien"]},
            {"name": "empty", "type": "VARCHAR", "required": False, "accepted_values": []},
            {"name": "null_only", "type": "VARCHAR", "required": False, "accepted_values": [None]},
        ],
        "rules": [{"name": "literal", "when": "empty = 'empty'", "assert": "empty IS NOT NULL"}],
    }
    checks = expectations(contract)["error"]
    assert checks["required.a`b"] == "`a``b` IS NOT NULL"
    assert "'O''Brien'" in checks["accepted_values.a`b"]
    assert checks["accepted_values.empty"] == "(`empty` IS NOT NULL AND (FALSE))"
    assert checks["accepted_values.null_only"] == "(`null_only` IS NULL OR (FALSE))"
    assert "`empty` = 'empty'" in checks["literal"]


def test_contract_imports_remain_compatible() -> None:
    assert LegacyContract is Contract
    assert legacy_load_contract is load_contract
