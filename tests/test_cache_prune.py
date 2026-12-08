import os

from roster_gen.sources.espn import PRUNE_AGE, prune_cache

NOW = 2_000_000_000


def _file(d, name, age):
    p = d / name
    p.write_text("{}")
    os.utime(p, (NOW - age, NOW - age))
    return p


def test_prune_removes_expired_and_old_tone_files(tmp_path):
    old_stats = _file(tmp_path, "stats_1.json", PRUNE_AGE + 60)
    old_tmp = _file(tmp_path, "stats_2.json.123.tmp", PRUNE_AGE + 60)
    tone_v1 = _file(tmp_path, "tone_v1_5.json", 60)
    fresh = _file(tmp_path, "stats_3.json", 60)
    tones = _file(tmp_path, "tones.json", PRUNE_AGE * 4)
    other = _file(tmp_path, "notes.txt", PRUNE_AGE * 4)

    removed, freed = prune_cache(cache_dir=str(tmp_path), now=NOW)

    assert removed == 3 and freed == 6
    assert not old_stats.exists() and not old_tmp.exists() and not tone_v1.exists()
    assert fresh.exists() and tones.exists() and other.exists()


def test_prune_missing_dir(tmp_path):
    assert prune_cache(cache_dir=str(tmp_path / "missing"), now=NOW) == (0, 0)
