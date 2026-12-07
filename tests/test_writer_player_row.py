from types import SimpleNamespace

from roster_gen.db import writer


class FakeTable:
    def __init__(self, names):
        self.fields = [SimpleNamespace(name=n, is_string=n in ("PFNA", "PLNA")) for n in names]
        self.vals = {n: 7 for n in names}

    def set_int(self, rec, name, v):
        self.vals[name] = v

    def set_str(self, rec, name, v):
        self.vals[name] = v

    def get_int(self, rec, name):
        return self.vals[name]


FIELDS = ["PFNA", "PLNA", "PWGT", "TGID", "PPOS", "PYEA", "PRSD", "PHGT", "PJEN",
          "RCHD", "PGID", "POID", "PRBK", "PRBS", "PRTR", "PRSH", "PLSH", "BSAA", "PGHE"]

PLAYER = {"first": "Gunner", "last": "Stockton", "weight": 220, "team": 30, "pos": 0,
          "year": 3, "redshirt": 1, "height": 73, "jersey": 14, "hometown_code": 2350}
ATTRS = {"PRBK": 40, "PRBS": 41, "PRTR": 42}


def _row(base_body):
    t = FakeTable(FIELDS)
    orig = writer._find_closest_body
    writer._find_closest_body = lambda *a, **k: base_body
    try:
        writer._set_player_row(t, None, PLAYER, ATTRS, base_db=object())
    finally:
        writer._find_closest_body = orig
    return t.vals


def test_body_copy_does_not_overwrite_redshirt_or_ratings():
    # A look-alike base player whose redshirt/ratings differ must not leak in.
    v = _row({"PRSD": 0, "PRBK": 99, "PRBS": 99, "PRTR": 99, "PRSH": 3, "BSAA": 5})
    assert v["PRSD"] == 2
    assert (v["PRBK"], v["PRBS"], v["PRTR"]) == (40, 41, 42)
    assert v["PRSH"] == 3 and v["BSAA"] == 5   # appearance still copied


def test_fallback_reset_keeps_redshirt_and_ratings():
    v = _row(None)
    assert v["PRSD"] == 2
    assert (v["PRBK"], v["PRBS"], v["PRTR"]) == (40, 41, 42)
    assert v["PRSH"] == 0 and v["PLSH"] == 0 and v["BSAA"] == 0


def test_body_index_excludes_non_body_fields():
    for name in ("PRSD", "PRBK", "PRBS", "PRTR"):
        assert not writer._is_body_field(name)
    for name in ("PRSH", "PLSH", "BSAA", "PGHE"):
        assert writer._is_body_field(name)
