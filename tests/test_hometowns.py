import csv

from roster_gen.sources.hometowns import (
    DATA_FILE, STATE_BLOCKS, load_hometowns, normalize_city, resolve_hometown,
    state_fallbacks, state_of_code,
)


def test_every_code_is_in_its_state_block():
    with open(DATA_FILE, newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) > 4000
    for r in rows:
        assert r["city"]
        assert state_of_code(int(r["code"])) == r["state"]


def test_known_base_save_codes():
    # Codes read from a 2013-14 base save for well-known players.
    table = load_hometowns()
    assert table["AL"]["mobile"] == 77          # AJ McCarron
    assert table["AL"]["hueytown"] == 86        # Jameis Winston
    assert table["HI"]["honolulu"] == 2581      # Marcus Mariota (typo fixed)
    assert table["TX"]["kerrville"] == 10842    # Johnny Manziel


def test_normalize_abbreviations():
    assert normalize_city("St. Louis") == normalize_city("Saint Louis")
    assert normalize_city("Ft. Lauderdale") == normalize_city("Fort Lauderdale")


def test_resolve_exact_and_abbreviation():
    assert resolve_hometown("Kerrville", "TX", "USA") == (10842, "exact")
    code, how = resolve_hometown("Fort Lauderdale", "FL", "USA")
    assert how == "exact" and state_of_code(code) == "FL"
    code, how = resolve_hometown("Saint Louis", "MO", "USA")
    assert how == "exact" and state_of_code(code) == "MO"


def test_resolve_close_match():
    code, how = resolve_hometown("Kerrvile", "TX", "USA")
    assert (code, how) == (10842, "close")


def test_close_match_rejects_different_towns():
    for city, st in [("West Point", "GA"), ("White Springs", "FL"), ("Aston", "PA"),
                     ("Bristow", "VA"), ("Clinton", "NJ"), ("Coronado", "CA"),
                     ("Radcliff", "KY")]:
        assert resolve_hometown(city, st, "USA")[1] != "close"


def test_list_abbreviations_and_consolidated_cities():
    table = load_hometowns()
    assert resolve_hometown("North Little Rock", "AR", "USA")[1] == "exact"
    assert resolve_hometown("Palm Beach Gardens", "FL", "USA")[1] == "exact"
    assert resolve_hometown("Nashville", "TN", "USA") == (table["TN"]["nashville-davidson"], "exact")
    assert resolve_hometown("Brooklyn", "NY", "USA") == (table["NY"]["new york"], "exact")


def test_unknown_town_falls_back_to_state():
    fb = state_fallbacks([10842, 10842, 10833])
    assert resolve_hometown("Nowhereville", "TX", "USA", fb) == (10842, "state")
    code, how = resolve_hometown("Nowhereville", "WY", "USA")
    assert how == "state" and state_of_code(code) == "WY"


def test_foreign_or_missing_birthplace_keeps_base():
    assert resolve_hometown("Sydney", "", "Australia") == (None, None)
    assert resolve_hometown("", "", "") == (None, None)


def test_canada_uses_cn_block():
    code, _ = resolve_hometown("Toronto", "ON", "Canada")
    assert code is not None and state_of_code(code) == "CN"


def test_state_blocks_cover_table():
    assert set(load_hometowns()) <= set(STATE_BLOCKS)
