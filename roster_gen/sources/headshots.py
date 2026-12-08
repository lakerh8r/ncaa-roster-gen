"""Match each player's in-game face to the skin tone in his ESPN headshot.

NCAA 14's face models (PLAY.PGHE) are roughly ordered from lighter to darker
skin. data/face_tones.csv pairs face numbers with skin tones measured from
the ESPN headshots of base-save players who use them; a new player gets a
face that players of similar measured tone use.

Tone is measured as ITA (Individual Typology Angle, a dermatology scale
computed from CIE L*a*b*): higher is lighter. Only the photo is used.
"""
import bisect
import csv
import io
import json
import math
import os
import threading
import time
import zlib
from pathlib import Path

from roster_gen.sources.espn import CACHE_DIR, _client

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "face_tones.csv"

# ESPN's resizer: a 200px image is ~30 KB instead of ~300 KB and measures
# within a few ITA degrees of the full-size photo.
HEADSHOT_URL = ("https://a.espncdn.com/combiner/i?img=/i/headshots/"
                "college-football/players/full/{id}.png&w=200&h=146")

TONE_TTL = 86400 * 90   # a player's photo rarely changes within a season
TONE_MISSING_TTL = 86400 * 7

# How many calibration players of nearest tone a face is drawn from. More
# gives more variety of faces; fewer follows the measured tone more tightly.
NEIGHBORS = 25

# ESPN headshots are framed the same way: on a 600x436 canvas, this box
# covers the cheeks, nose and upper lip, below the eyes and above most beards.
_BOX = (250, 165, 350, 215)
_MIN_SKIN_PIXELS = 200


def _srgb_to_lab(rgb):
    def lin(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (lin(x) for x in rgb)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(u):
        return u ** (1 / 3) if u > 0.008856 else 7.787 * u + 16 / 116

    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def measure_ita(img):
    """Skin tone (ITA degrees) of an ESPN headshot, or None if unreadable."""
    im = img.convert("RGBA").resize((600, 436))
    x0, y0, x1, y1 = _BOX
    labs = []
    for yy in range(y0, y1, 2):
        for xx in range(x0, x1, 2):
            r, g, b, a = im.getpixel((xx, yy))
            # Opaque, skin-like pixels only: drops transparent background,
            # jersey blue and grey placeholder silhouettes.
            if a < 250 or not (r > b and r >= g * 0.9):
                continue
            labs.append(_srgb_to_lab((r, g, b)))
    if len(labs) < _MIN_SKIN_PIXELS:
        return None
    labs.sort(key=lambda v: v[0])
    mid = labs[len(labs) // 4: len(labs) * 3 // 4]  # drop shadows and highlights
    lum = sum(v[0] for v in mid) / len(mid)
    yb = sum(v[2] for v in mid) / len(mid)
    return math.degrees(math.atan2(lum - 50, yb))


def _fetch_tone(espn_id):
    """Download a headshot and measure it in memory; the photo is not kept.

    Returns (found, ita): found=False on a transient failure (retry next run),
    True with ita=None when there is no photo or it can't be read.
    """
    from PIL import Image

    try:
        r = _client().get(HEADSHOT_URL.format(id=espn_id))
    except Exception:
        return False, None
    if r.status_code == 404:
        return True, None
    if r.status_code != 200:
        return False, None
    try:
        ita = measure_ita(Image.open(io.BytesIO(r.content)))
    except Exception:
        ita = None
    return True, (round(ita, 2) if ita is not None else None)


# Measured tones live in one small file, rewritten each run with only the
# players on that run's rosters, so it stays at about one season's size
# (~0.5 MB) no matter how many years the generator is run.
TONES_FILE = os.path.join(CACHE_DIR, "tones.json")
_tones_lock = threading.Lock()


def load_tones(path=TONES_FILE):
    try:
        with open(path) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_tones(tones, keep_ids, path=TONES_FILE):
    keep = {str(i) for i in keep_ids}
    data = {k: v for k, v in tones.items() if k in keep}
    tmp = f"{path}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w") as f:
            json.dump(data, f, separators=(",", ":"))
        os.replace(tmp, path)  # atomic: a killed run never leaves a half file
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def headshot_tone(espn_id, tones, now=None):
    """Measured skin tone (ITA) for a player, or None (no photo, unreadable).

    `tones` is the dict from load_tones(); new measurements are added to it.
    """
    if not espn_id:
        return None
    key = str(espn_id)
    now = time.time() if now is None else now
    with _tones_lock:
        hit = tones.get(key)
    if isinstance(hit, dict):
        ttl = TONE_TTL if hit.get("ita") is not None else TONE_MISSING_TTL
        if now - hit.get("ts", 0) < ttl:
            return hit.get("ita")
    found, ita = _fetch_tone(espn_id)
    if found:
        with _tones_lock:
            tones[key] = {"ita": ita, "ts": now}
    return ita


_table = None


def _calibration():
    global _table
    if _table is None:
        rows = []
        with open(DATA_FILE, newline="") as f:
            for row in csv.DictReader(line for line in f if not line.startswith("#")):
                rows.append((float(row["ita"]), int(row["pghe"])))
        rows.sort()
        _table = rows
    return _table


def face_for_tone(ita, key):
    """Pick a face number used by base players whose tone is nearest `ita`.

    `key` (the ESPN id) makes the pick stable from run to run, so a player
    keeps the same face, while different players of similar tone vary.
    """
    table = _calibration()
    i = bisect.bisect_left(table, (ita, -1))
    lo, hi = i, i
    while hi - lo < min(NEIGHBORS, len(table)):
        if lo > 0 and (hi >= len(table) or ita - table[lo - 1][0] <= table[hi][0] - ita):
            lo -= 1
        else:
            hi += 1
    window = table[lo:hi]
    # The calibration is noisy (roster makers sometimes gave a player an
    # off-tone face), so the neighbors first vote on a tone band and the face
    # is drawn only from that band: one stray neighbor can't be picked. A tie
    # goes to the band with the neighbor closest in tone.
    votes, nearest = {}, {}
    for t_ita, f in window:
        b = face_band(f)
        votes[b] = votes.get(b, 0) + 1
        nearest[b] = min(nearest.get(b, math.inf), abs(t_ita - ita))
    band = max(votes, key=lambda b: (votes[b], -nearest[b]))
    faces = [f for _, f in window if face_band(f) == band]
    return faces[zlib.crc32(str(key).encode()) % len(faces)]


# Face numbers group into tone bands (median measured ITA per band, from the
# calibration: about 41, 20, -3 and -20).
FACE_BANDS = (100, 160, 200)


def face_band(pghe):
    """0 = lightest band of face models ... 3 = darkest."""
    return bisect.bisect_right(FACE_BANDS, pghe)
