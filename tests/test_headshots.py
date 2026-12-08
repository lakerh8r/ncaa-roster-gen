from PIL import Image

from roster_gen.sources import headshots
from roster_gen.sources.headshots import _calibration, face_for_tone, measure_ita


def _headshot(rgb):
    """A 600x436 transparent canvas with a solid 'face' over the sampled box."""
    im = Image.new("RGBA", (600, 436), (0, 0, 0, 0))
    im.paste(Image.new("RGBA", (200, 160), rgb + (255,)), (200, 100))
    return im


def test_lighter_skin_measures_higher_ita():
    light = measure_ita(_headshot((225, 185, 160)))
    medium = measure_ita(_headshot((180, 130, 95)))
    dark = measure_ita(_headshot((95, 62, 45)))
    assert light > medium > dark


def test_unreadable_photo_returns_none():
    assert measure_ita(Image.new("RGBA", (600, 436), (0, 0, 0, 0))) is None
    # Grey silhouette placeholder: no skin-like pixels.
    assert measure_ita(_headshot((128, 128, 128))) is None


def test_face_follows_tone():
    light = [face_for_tone(50, k) for k in range(200)]
    dark = [face_for_tone(-40, k) for k in range(200)]
    assert sum(light) / len(light) < 100 < sum(dark) / len(dark)
    known = {pghe for _, pghe in _calibration()}
    assert set(light) <= known and set(dark) <= known


def test_face_is_stable_per_player():
    assert face_for_tone(10.0, "4695600") == face_for_tone(10.0, "4695600")


def test_face_handles_tone_beyond_calibration():
    assert face_for_tone(500, "a") in {p for _, p in _calibration()}
    assert face_for_tone(-500, "a") in {p for _, p in _calibration()}


def test_neighbors_window_size():
    table = _calibration()
    lo_ita, hi_ita = table[0][0], table[-1][0]
    for ita in (lo_ita, (lo_ita + hi_ita) / 2, hi_ita):
        # every pick comes from a window of NEIGHBORS calibration rows
        faces = {face_for_tone(ita, k) for k in range(500)}
        assert 1 <= len(faces) <= headshots.NEIGHBORS


def test_face_comes_from_majority_band():
    from roster_gen.sources.headshots import face_band
    for ita in (-40, -20, 0, 20, 40, 55):
        bands = {face_band(face_for_tone(ita, k)) for k in range(300)}
        assert len(bands) == 1


def test_save_tones_keeps_only_current_players(tmp_path):
    path = str(tmp_path / "tones.json")
    tones = {"1": {"ita": 10.0, "ts": 1}, "2": {"ita": None, "ts": 1}, "3": {"ita": -5.0, "ts": 1}}
    headshots.save_tones(tones, {1, "3"}, path=path)
    assert headshots.load_tones(path) == {"1": {"ita": 10.0, "ts": 1}, "3": {"ita": -5.0, "ts": 1}}
    assert [p.name for p in tmp_path.iterdir()] == ["tones.json"]  # no .tmp left


def test_load_tones_tolerates_missing_or_bad_file(tmp_path):
    assert headshots.load_tones(str(tmp_path / "nope.json")) == {}
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert headshots.load_tones(str(bad)) == {}


def test_headshot_tone_uses_fresh_entries_and_refetches_expired(monkeypatch):
    calls = []
    monkeypatch.setattr(headshots, "_fetch_tone", lambda i: (calls.append(i), (True, 7.5))[1])
    now = 10_000_000
    tones = {"1": {"ita": 20.0, "ts": now - 60},                                  # fresh
             "2": {"ita": 20.0, "ts": now - headshots.TONE_TTL - 1},              # expired
             "3": {"ita": None, "ts": now - headshots.TONE_MISSING_TTL - 1}}      # expired miss
    assert headshots.headshot_tone("1", tones, now=now) == 20.0
    assert headshots.headshot_tone("2", tones, now=now) == 7.5
    assert headshots.headshot_tone("3", tones, now=now) == 7.5
    assert headshots.headshot_tone("4", tones, now=now) == 7.5
    assert calls == ["2", "3", "4"]
    assert tones["4"] == {"ita": 7.5, "ts": now}


def test_transient_failure_is_not_stored(monkeypatch):
    monkeypatch.setattr(headshots, "_fetch_tone", lambda i: (False, None))
    tones = {}
    assert headshots.headshot_tone("9", tones) is None
    assert tones == {}
