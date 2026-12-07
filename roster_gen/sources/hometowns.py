"""Map ESPN birthplaces to NCAA 14 hometown codes (PLAY.RCHD).

The game stores a hometown as a 14-bit code. Each state owns a block of 256
codes (state = code // 256), most of them unused padding. The code -> town
list in data/hometowns.csv was built from docs/Hometown Codes.ods and checked
against known players in a 2013-14 base save.
"""
import csv
import difflib
import re
from collections import Counter
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "hometowns.csv"

# Block order of the 256-code state ranges in the game's table.
STATE_BLOCKS = [
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID",
    "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS",
    "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK",
    "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV",
    "WI", "WY", "CN", "DC",
]

FUZZY_CUTOFF = 0.85

# Abbreviations used by the game's list (and sometimes ESPN), expanded per word.
_WORD_ABBREV = {
    "st": "saint", "ste": "sainte", "ft": "fort", "mt": "mount",
    "hts": "heights", "pt": "point", "bch": "beach", "spgs": "springs",
}
# Single-letter directions, only as the first word ("N Little Rock").
_LEAD_DIRECTION = {"e": "east", "w": "west", "n": "north", "s": "south"}
_SUFFIX = re.compile(r"\s+(township|twp|city|village|borough|town)$")
_NYC_BOROUGHS = {"brooklyn", "bronx", "the bronx", "queens", "manhattan", "staten island"}

_TABLE = None


def normalize_city(name):
    s = (name or "").lower().strip()
    s = re.sub(r"[^a-z0-9 \-]+", " ", s.replace("'", ""))
    words = s.replace("-", " - ").split()
    words = [_WORD_ABBREV.get(w, w) for w in words]
    if words and words[0] in _LEAD_DIRECTION:
        words[0] = _LEAD_DIRECTION[words[0]]
    return " ".join(words).replace(" - ", "-")


def _plausible(a, b):
    """Guard for fuzzy matches: allow typos, not different towns.

    Rejects pairs such as West Point/East Point or White Springs/Winter Springs:
    every word must start with the same letter and at most one word may differ.
    """
    if a.replace(" ", "") == b.replace(" ", ""):
        return True
    wa, wb = a.split(), b.split()
    if len(wa) != len(wb):
        return False
    diffs = [(x, y) for x, y in zip(wa, wb) if x != y]
    if len(diffs) != 1:
        return False
    x, y = diffs[0]
    if x[0] != y[0]:
        return False
    if sorted(x) == sorted(y):  # transposed letters: Detroit/Detriot
        return True
    if difflib.SequenceMatcher(None, x, y).ratio() >= 0.88:
        return True
    # A small slip in one word of a longer name: Villa Rica/Villa Rice.
    return len(wa) > 1 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.9


def state_of_code(code):
    """Two-letter state for a hometown code, or None if out of range."""
    i = code // 256
    return STATE_BLOCKS[i] if 0 <= i < len(STATE_BLOCKS) else None


def load_hometowns():
    """Return {state: {normalized_city: code}}; duplicate towns keep the lowest code."""
    global _TABLE
    if _TABLE is None:
        table = {}
        with open(DATA_FILE, newline="") as f:
            for row in csv.DictReader(f):
                code = int(row["code"])
                towns = table.setdefault(row["state"], {})
                key = normalize_city(row["city"])
                if key not in towns or code < towns[key]:
                    towns[key] = code
        # Consolidated city-counties are listed hyphenated
        # ("Nashville-Davidson", "Lexington-Fayette"): also index the city part.
        for towns in table.values():
            for key, code in list(towns.items()):
                if "-" in key:
                    head = key.split("-", 1)[0]
                    towns.setdefault(head, code)
        _TABLE = table
    return _TABLE


def state_fallbacks(codes):
    """Most common hometown code per state among the given (base save) codes.

    Used when a player's town is not in the game's list: it stands in for the
    state's main football town, so at least the state is right.
    """
    by_state = {}
    for code in codes:
        st = state_of_code(code)
        if st:
            by_state.setdefault(st, Counter())[code] += 1
    return {st: c.most_common(1)[0][0] for st, c in by_state.items()}


def _home_state(state, country):
    country = (country or "").strip().upper()
    state = (state or "").strip().upper()
    if country in ("", "USA", "US", "UNITED STATES"):
        return state if state in STATE_BLOCKS else None
    if country in ("CANADA", "CAN", "CA"):
        return "CN"
    return None


def resolve_hometown(city, state, country=None, fallbacks=None):
    """Return (code, how) for a birthplace; how is exact|close|state|None.

    Returns (None, None) when no sensible code exists (no birthplace, or a
    country the game has no block for); the caller keeps the existing value.
    """
    st = _home_state(state, country)
    if st is None:
        return None, None
    towns = load_hometowns().get(st, {})
    key = normalize_city(city)
    if st == "NY" and key in _NYC_BOROUGHS:
        key = "new york"
    if key:
        candidates = [key]
        stripped = _SUFFIX.sub("", key)
        if stripped != key:
            candidates.append(stripped)
        for k in candidates:
            if k in towns:
                return towns[k], "exact"
        for close in difflib.get_close_matches(key, towns.keys(), n=3, cutoff=FUZZY_CUTOFF):
            if _plausible(key, close):
                return towns[close], "close"
    fb = (fallbacks or {}).get(st)
    if fb is not None:
        return fb, "state"
    if towns:
        return min(towns.values()), "state"
    return None, None
