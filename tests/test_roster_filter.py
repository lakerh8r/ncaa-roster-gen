from roster_gen.pipeline import IN_SEASON_MIN_PLAYERS, _keep_player, _season_in_progress

SEASON = 2026


def _p(cls, seasons=(), status="active", exp=3):
    return {"_class": cls, "experience": exp, "_status": status,
            "_stats_raw": {str(s): {"tackles": 1.0} for s in seasons}}


def test_late_season_drops_upperclassman_without_current_stats():
    # Bryson Barnes case: SR QB, big 2025, nothing in 2026.
    keep, reason = _keep_player(_p("SR", [2023, 2024, 2025]), SEASON, in_progress=True)
    assert not keep
    assert reason == "no 2026 stats"
    assert not _keep_player(_p("JR", [2025]), SEASON, in_progress=True)[0]


def test_preseason_keeps_upperclassman_with_prior_stats():
    assert _keep_player(_p("SR", [2025]), SEASON, in_progress=False)[0]
    assert _keep_player(_p("JR", [2025]), SEASON, in_progress=False)[0]


def test_late_season_keeps_players_it_should():
    assert _keep_player(_p("SR", [2025, 2026]), SEASON, in_progress=True)[0]
    # Never recorded a stat (typical lineman): no evidence either way.
    assert _keep_player(_p("SR", []), SEASON, in_progress=True)[0]
    # Underclassmen and freshmen are left alone.
    assert _keep_player(_p("SO", [2025]), SEASON, in_progress=True)[0]
    assert _keep_player(_p("FR", [], exp=0), SEASON, in_progress=True)[0]


def test_existing_rules_unchanged():
    assert not _keep_player(_p("SR", [2025, 2026], status="out"), SEASON)[0]
    assert _keep_player(_p("SR", [], exp=4), SEASON)[0]
    assert _keep_player(_p("SR", [2024]), SEASON)[0]
    assert _keep_player(_p("SR", [2021, 2022]), SEASON) == (False, "graduated")


def test_season_in_progress_threshold():
    played = [_p("SR", [2026])] * IN_SEASON_MIN_PLAYERS
    assert _season_in_progress(played, SEASON)
    assert not _season_in_progress(played[:-1] + [_p("SR", [2025])], SEASON)
