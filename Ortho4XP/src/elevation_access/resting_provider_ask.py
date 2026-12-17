"""Ask when the preferred elevation source is resting: wait, or build now.

Owner 2026-12-10 (#2426, RULINGS 2026-12-10d): "The app should prompt the
user if the normal service is unavailable, just like a slow download".
A provider that refused a query rests (:mod:`elevation_access.
refusal_rest`); while it rests the tile's inset pass skips it, so the
airports it covers keep only a lower-ranked cached raster (or the base
DEM), and the airport's frame check (``airport_inset_frame_problem``)
would refuse them as a cold frame.  In the app that is the user's
choice, not a stop:

* **Wait** -- the build waits until the rest ends (the time is known: the
  refusal's stamp plus ``REST_S``), then runs the inset pass again, which
  asks the provider; Stop or "Cancel this tile" ends the wait;
* **Build now** -- the airports solve on the coarser data; the providers
  ride to the solve as ``tile.excused_dem_providers`` and its provenance
  records the degraded frame.

The question is the large-download ask's (:mod:`elevation_access.
large_download_ask`): a titled ``task_meter`` flag that both front ends
show as the ``SlowStep`` alert, verbatim, with the engine's button words.
With nobody to ask (the CLI, a harness build, the alert switched off) or
no reply in :data:`ASK_WAIT_S`, nothing is excused: the frame check
decides as before, and ``--allow-degraded-dem`` stays the CLI's answer.
"""

from __future__ import annotations

import time

import O4_UI_Utils as UI

from elevation_access import refusal_rest
from elevation_access.large_download_ask import (ask_question,
                                                 someone_listening)

__all__ = ["ASK_WAIT_S", "MAX_WAITS", "settle_resting_providers"]

#: How long the build waits for the user's reply.
ASK_WAIT_S = 600.0
#: A provider asked again after its rest may refuse again; the build asks
#: at most this many times before the frame check decides.
MAX_WAITS = 3
_WAIT_POLL_S = 5.0


def _resting_providers_of_tile(tile, insets, airports=None, now=None):
    """``{"until": epoch, "codes": [...], "airports": {ICAO: fallback}}``
    for the tile's inset airports (``airports``: the idents to judge,
    default all) whose only unanswered providers are resting and not yet
    excused, or ``None``.  ``fallback`` is the cached raster's provider
    code, ``None`` for the base elevation.  ``insets`` is the pipeline's
    inset module, handed in by the caller: this package never imports the
    pipeline (``test_elevation_access_registry``)."""

    wanted = None if airports is None else {str(a).upper() for a in airports}
    excused = set(getattr(tile, "excused_dem_providers", ()) or ())
    providers = getattr(tile, "airport_elevation_providers", "auto")
    codes, found = set(), {}
    for (icao, box) in sorted(insets.inset_index_boxes(tile.lat,
                                                       tile.lon).items()):
        if wanted is not None and icao not in wanted:
            continue
        (resting, fallback) = insets.resting_inset_providers(
            tile.lat, tile.lon, icao, box, providers, now)
        resting = [code for code in resting if code not in excused]
        if resting:
            codes.update(resting)
            found[icao] = fallback
    if not found:
        return None
    ends = [refusal_rest.rest_ends_at(code, now) for code in sorted(codes)]
    return {"codes": sorted(codes), "airports": found,
            "until": max(end for end in ends if end is not None)}


def _clock(epoch, now):
    """``14:05`` today, ``Fri 14:05`` on another day (local time)."""
    same_day = time.localtime(epoch)[:3] == time.localtime(now)[:3]
    return time.strftime("%H:%M" if same_day else "%a %H:%M",
                         time.localtime(epoch))


def _have_text(airports):
    """What each airport would solve on now."""
    parts = ["%s has %s cached" % (icao, airports[icao])
             for icao in sorted(airports) if airports[icao]]
    bare = sorted(icao for icao in airports if not airports[icao])
    if bare:
        parts.append("%s %s only the base elevation"
                     % (", ".join(bare), "has" if len(bare) == 1 else "have"))
    return "; ".join(parts)


def _words(found, now):
    """The question, every word the engine's (both front ends show it)."""
    until = _clock(found["until"], now)
    hours = max(0.0, (found["until"] - now) / 3600.0)
    providers = ", ".join(found["codes"])
    return {
        "title": "%s is resting: wait for better elevation, or build now?"
                 % providers,
        "what": "%s, the preferred elevation source for %s, refused a "
                "query and is not asked again until %s (in %.0f h). %s."
                % (providers, ", ".join(sorted(found["airports"])), until,
                   hours, _have_text(found["airports"])),
        "why": "Wait: the build waits until %s, then asks %s. Build now: "
               "these airports use the coarser data, and the build "
               "records it." % (until, providers),
        "continue_label": "Wait until %s" % until,
        "coarser_label": "Build now with coarser data",
    }


def _wait_for_rest(found):
    """Sleep until the rest ends; False when the build was stopped."""
    UI.step_detail("waiting for %s until %s" % (
        ", ".join(found["codes"]), _clock(found["until"], time.time())))
    try:
        while time.time() <= found["until"]:
            if UI.red_flag:
                return False
            time.sleep(min(_WAIT_POLL_S,
                           max(0.01, found["until"] - time.time())))
        return not UI.red_flag
    finally:
        UI.step_detail("")


def _excuse(tile, stem, found):
    """"Build now": the codes ride to the solve on the tile."""
    tile.excused_dem_providers = tuple(sorted(
        set(getattr(tile, "excused_dem_providers", ()) or ())
        | set(found["codes"])))
    UI.vprint(1, "   [insets] %s: building now without resting %s (your "
              "answer): %s use the coarser data." % (
                  stem, ", ".join(found["codes"]),
                  ", ".join(sorted(found["airports"]))))


def settle_resting_providers(tile, airports, refetch, insets,
                             wait_s=ASK_WAIT_S):
    """Ask the user about the tile's resting preferred providers (module
    doc) and act on the answer: ``refetch()`` re-runs the inset pass after
    a wait (``insets``: the caller's inset module); "Build now" lands
    the codes on ``tile.excused_dem_providers``.
    Returns the answer last acted on (``"wait"``, ``"build_now"``) or
    ``None`` (nothing resting, nobody to ask, no reply, stopped)."""
    stem = "%+03d%+04d" % (tile.lat, tile.lon)
    answer = None
    for _round in range(MAX_WAITS):
        found = _resting_providers_of_tile(tile, insets, airports)
        if found is None:
            return answer
        if not someone_listening():
            return None
        words = _words(found, time.time())
        reply = ask_question("resting_provider:%s" % stem, words,
                             "provider_resting", wait_s)
        answer = {"continue": "wait", "coarser": "build_now"}.get(reply)
        if answer is None:
            UI.vprint(1, "   [insets] %s: %s - nobody answered, so the "
                      "frame check decides (the airports refuse as a cold "
                      "frame)." % (stem, words["title"]))
            return None
        if answer == "build_now":
            _excuse(tile, stem, found)
            return answer
        UI.vprint(1, "   [insets] %s: waiting for %s until %s (your answer)."
                  % (stem, ", ".join(found["codes"]),
                     _clock(found["until"], time.time())))
        if not _wait_for_rest(found):
            return None
        refetch()
    return answer
