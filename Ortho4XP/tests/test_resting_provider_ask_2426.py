"""#2426 (RULINGS 2026-12-10d): a preferred elevation provider resting from
a refusal, over an airport with a lower-ranked cached raster, is the
user's choice in the app -- the question reaches the slow-step alert with
the provider, the airport, the rest's end and the fallback; "Build now"
excuses the provider (the frame check then passes, degraded on the
record), "Wait" sleeps until the rest ends and re-runs the inset pass.
Nobody to ask: nothing is excused and the frame check refuses as before.
"""

from __future__ import annotations

import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from test_fetch_cache_predicates import _unasked_provider_world  # noqa: E402

from elevation_access import refusal_rest as REST  # noqa: E402
from elevation_access import resting_provider_ask as RASK  # noqa: E402
from o4_engine import slow_step, task_meter  # noqa: E402

import O4_Airport_Elevation_Insets as _INSETS  # noqa: E402

BOX = [31.1, 30.1, 31.2, 30.2]


def _resting_world(monkeypatch, tmp_path, rest_until=None):
    """HECA on its cached OLD30M raster; NEW1M ranked above it, never
    asked, resting until ``rest_until`` (epoch; default in 7 h)."""
    tile, _defs, index = _unasked_provider_world(monkeypatch, tmp_path)
    index({"OLD30M": "ok"})
    at = (time.time() + 7 * 3600 if rest_until is None
          else rest_until) - REST.REST_S
    state = {"rest": {"at": at, "reason": "refused", "query": "KAPF"}}

    def resting(code, now=None):
        now = time.time() if now is None else now
        record = state["rest"]
        if code != "NEW1M" or record is None:
            return None
        return record if now - record["at"] < REST.REST_S else None

    monkeypatch.setattr(REST, "resting_refusal", resting)
    monkeypatch.setattr(REST, "_NOTED", set())
    return tile, state


def _ask_in_thread(tile, refetch, wait_s=10):
    result = {}
    thread = threading.Thread(target=lambda: result.update(
        answer=RASK.settle_resting_providers(tile, ["HECA"], refetch, _INSETS,
                                             wait_s=wait_s)))
    thread.start()
    return thread, result


def _poll_question(watch):
    deadline = time.monotonic() + 5
    event = None
    while event is None and time.monotonic() < deadline:
        event = watch.poll()
        time.sleep(0.01)
    return event


def test_the_frame_check_names_the_resting_provider_and_excuse_clears_it(
        monkeypatch, tmp_path):
    import O4_Airport_Elevation_Insets as INSETS

    _resting_world(monkeypatch, tmp_path)
    (kind, _text) = INSETS.airport_inset_frame_problem(30, 31, "HECA", BOX)
    assert kind == "missing"                          # the #2038-era stop
    assert INSETS.resting_inset_providers(30, 31, "HECA", BOX) == (
        ["NEW1M"], "OLD30M")
    assert INSETS.airport_inset_frame_problem(
        30, 31, "HECA", BOX, excused=("NEW1M",)) is None


def test_build_now_excuses_the_resting_provider(monkeypatch, tmp_path):
    tile, _state = _resting_world(monkeypatch, tmp_path)
    task_meter._reset_for_tests()
    sent = []
    watch = slow_step.SlowStepWatch(sent.append)
    watch.begin((30, 31), "dem", "elevation", enabled=True)
    refetched = []
    thread, result = _ask_in_thread(tile, lambda: refetched.append(1))
    event = _poll_question(watch)
    assert event.title.startswith("NEW1M is resting")
    assert event.reason == "phase_asks"
    for words in ("HECA", "OLD30M", "in 7 h"):
        assert words in event.message
    labels = dict(zip(event.options, event.option_labels, strict=True))
    assert labels["continue"].startswith("Wait until ")
    assert labels["coarser"] == "Build now with coarser data"
    assert watch.choose((30, 31), "coarser")
    thread.join(5)
    assert result["answer"] == "build_now"
    assert tile.excused_dem_providers == ("NEW1M",)
    assert refetched == []
    watch.end()
    task_meter._reset_for_tests()


def test_wait_sleeps_until_the_rest_ends_then_refetches(monkeypatch,
                                                        tmp_path):
    tile, state = _resting_world(monkeypatch, tmp_path,
                                 rest_until=time.time() + 0.3)
    monkeypatch.setattr(RASK, "_WAIT_POLL_S", 0.02)
    task_meter._reset_for_tests()
    watch = slow_step.SlowStepWatch(lambda event: None)
    watch.begin((30, 31), "dem", "elevation", enabled=True)

    def refetch():                    # the pass after the rest asks NEW1M
        state["rest"] = None
        refetched.append(time.time())

    refetched = []
    thread, result = _ask_in_thread(tile, refetch)
    assert _poll_question(watch) is not None
    assert watch.choose((30, 31), "continue")
    thread.join(5)
    assert result["answer"] == "wait"
    assert len(refetched) == 1
    assert not getattr(tile, "excused_dem_providers", ())
    watch.end()
    task_meter._reset_for_tests()


def test_with_nobody_to_ask_nothing_is_excused(monkeypatch, tmp_path):
    tile, _state = _resting_world(monkeypatch, tmp_path)
    monkeypatch.setattr(task_meter, "questions_reach_someone", lambda: False)
    assert RASK.settle_resting_providers(tile, ["HECA"], lambda: None, _INSETS) is None
    assert not getattr(tile, "excused_dem_providers", ())


def test_a_provider_that_is_not_resting_is_not_asked_about(monkeypatch,
                                                           tmp_path):
    tile, state = _resting_world(monkeypatch, tmp_path)
    state["rest"] = None
    monkeypatch.setattr(task_meter, "questions_reach_someone",
                        lambda: (_ for _ in ()).throw(AssertionError))
    assert RASK._resting_providers_of_tile(tile, _INSETS) is None
    assert RASK.settle_resting_providers(tile, ["HECA"], lambda: None, _INSETS) is None


def test_the_solve_frame_takes_the_excuse_and_records_the_degrade(
        monkeypatch, tmp_path):
    """The pool child's half: ``frame_state`` with the excused provider
    names no inset problem and says which provider was owed; the
    production DEM writes it into the provenance as degraded."""
    from types import SimpleNamespace

    import O4_File_Names as FNAMES
    from auto_patch_v2.airport import dem_production as PROD

    _resting_world(monkeypatch, tmp_path)
    (_state, cold) = PROD.frame_state(FNAMES.Elevation_dir, FNAMES.OSM_dir,
                                      30, 31, "HECA", BOX)
    assert any("NEW1M" in problem for problem in cold)
    (state, problems) = PROD.frame_state(FNAMES.Elevation_dir,
                                         FNAMES.OSM_dir, 30, 31, "HECA",
                                         BOX, excused=("NEW1M",))
    assert not any("NEW1M" in problem for problem in problems)
    assert state["airport_inset_excused"] == ["NEW1M"]
    lines = []
    dem = SimpleNamespace(provenance={}, _out=lines.append)
    PROD.ProductionDem._record_excused(dem, "+30+031", state)
    assert "NEW1M" in dem.provenance["degraded"]
    assert "user's choice" in dem.provenance["degraded"]
    assert lines and "DEGRADED" in lines[0]
