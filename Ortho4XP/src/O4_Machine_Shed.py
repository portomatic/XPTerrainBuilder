"""THE SHED POLICY — what the machine watch (``O4_Machine_Watch``) does to
the running lane trees (``O4_Machine_Trees``) as the machine's memory
strain rises and falls.  Owner 2026-12-09T05:20:38Z, verbatim: "You don't
have to go to one run at a time, you're just supposed to monitor memory
pressure, why isn't our system working to manage that?"; standing rule
2026-11-25T18:12Z: use all available resources, scale back when other
apps need them.

Admission (``O4_Machine_Memory.admits``) decides what STARTS; this decides
what keeps RUNNING.  The strain is the ledger's own two readings: the
kernel's pressure level and the compressor's (``O4_Machine_Compressor``),
the worse of the two.

* **warn** — pause (SIGSTOP) the NEWEST running lane tree, then one more
  every ``settle_s`` while the strain lasts (newest first: it has done the
  least work, and it is what tipped the machine).  A paused tree holds its
  memory but takes no more, and the kernel can compress or swap its pages
  for the owner's apps.
* **critical** — pause every running lane tree at once.
* **progress** — when every lane tree is paused and the strain is still
  ``warn`` after ``stuck_s``, the OLDEST paused tree runs alone (the
  ledger's progress rule, and RULINGS 2026-11-30g for the app: the one
  nearest its end continues alone); it is not paused again below
  ``critical``.
* **terminate** — when every lane tree is paused and the strain is still
  TERMINAL (the kernel's ``critical``, or the compressor's segment use at
  its critical mark — the reading both 2026-12-02 panics hit; a swapfile
  count alone never terminates) after ``critical_s``, the NEWEST tree is
  sent SIGTERM (never SIGKILL: the resource tracker ignores SIGTERM and
  frees the tree's shared memory), one every ``settle_s``.
* **resume** — once the strain has been ``normal`` for ``calm_s``, the
  OLDEST paused tree is resumed (SIGCONT), then one more every ``settle_s``
  — the machine refills gradually and a renewed strain pauses again.

The owner's app, X-Plane and whoever started the watch are never in a
lane tree (``O4_Machine_Trees``), so nothing here can touch them.

Pure: :meth:`Policy.step` maps (time, strain, trees) to actions; the watch
applies them.  Standard library only.
"""
from __future__ import annotations

from dataclasses import dataclass, field

__all__ = ["LAW", "Action", "Policy"]

#: THE SHED LAW (seconds).  ``settle_s``: what one pause, resume or
#: termination is given to show in the pressure before the next (the
#: kernel's level follows a change in ~5-10 s; an ESTIMATE).  ``calm_s``:
#: how long the strain stays normal before the first resume (a burst that
#: passes does not resume into the next).  ``stuck_s``: every tree paused
#: and still ``warn`` this long — the oldest runs alone.  ``critical_s``:
#: every tree paused and still terminal this long — the newest is ended.
LAW = {
    "settle_s": 15.0,
    "calm_s": 30.0,
    "stuck_s": 120.0,
    "critical_s": 20.0,
}

_LEVELS = ("normal", "warn", "critical")


@dataclass(frozen=True)
class Action:
    """``pause`` | ``resume`` | ``terminate`` one lane tree, and why."""

    kind: str
    root: int
    label: str
    why: str


@dataclass
class Policy:
    """The shed state between two readings (module doc)."""

    law: dict = field(default_factory=lambda: dict(LAW))
    #: paused root -> (when, label)
    paused: dict = field(default_factory=dict)
    #: the tree that runs alone (the progress rule), or 0
    runner: int = 0
    last_shed: float = float("-inf")
    last_resume: float = float("-inf")
    calm_since: "float | None" = None
    all_paused_since: "float | None" = None

    def step(self, now: float, level: str, terminal: bool, trees,
             why: str = "") -> list:
        """The actions for this reading: ``level`` the strain
        (``normal``/``warn``/``critical``), ``terminal`` whether it is the
        terminal kind, ``trees`` the lane trees now (oldest first)."""
        level = level if level in _LEVELS else "normal"
        live = {t.root: t for t in trees}
        for root in [r for r in self.paused if r not in live]:
            del self.paused[root]          # it ended while paused
        if self.runner not in live:
            self.runner = 0
        if level == "normal":
            return self._calm(now, live)
        self.calm_since = None
        if not live:                       # strain, but no lane job to act on
            self.all_paused_since = None
            return []
        if level == "critical":
            self.runner = 0
        running = [t for t in trees
                   if t.root not in self.paused and t.root != self.runner]
        if running:
            self.all_paused_since = None
            return self._pause(now, level, running, why)
        if self.all_paused_since is None:
            self.all_paused_since = now
        held = now - self.all_paused_since
        if (terminal and held >= self.law["critical_s"]
                and now - self.last_shed >= self.law["settle_s"]):
            newest = max(trees, key=lambda t: (t.since, t.root))
            self.paused.pop(newest.root, None)
            if self.runner == newest.root:
                self.runner = 0
            self.last_shed = now
            return [Action("terminate", newest.root, newest.label,
                           "memory still at %s with every lane job paused "
                           "for %.0f s%s" % (level, held, _also(why)))]
        if (level == "warn" and not self.runner and self.paused
                and held >= self.law["stuck_s"]):
            oldest = min((live[r] for r in self.paused),
                         key=lambda t: (t.since, t.root))
            del self.paused[oldest.root]
            self.runner = oldest.root
            return [Action("resume", oldest.root, oldest.label,
                           "every lane job has been paused %.0f s at memory "
                           "pressure warn: the oldest runs alone so work "
                           "goes on" % held)]
        return []

    def _pause(self, now: float, level: str, running: list, why: str) -> list:
        if level == "warn":
            if now - self.last_shed < self.law["settle_s"]:
                return []
            running = [max(running, key=lambda t: (t.since, t.root))]
        self.last_shed = now
        out = []
        for tree in sorted(running, key=lambda t: (-t.since, -t.root)):
            self.paused[tree.root] = (now, tree.label)
            out.append(Action("pause", tree.root, tree.label,
                              "memory pressure %s%s" % (level, _also(why))))
        return out

    def _calm(self, now: float, live: dict) -> list:
        self.all_paused_since, self.runner = None, 0
        if self.calm_since is None:
            self.calm_since = now
        if (not self.paused or now - self.calm_since < self.law["calm_s"]
                or now - self.last_resume < self.law["settle_s"]
                or now - self.last_shed < self.law["settle_s"]):
            return []
        oldest = min((live[r] for r in self.paused),
                     key=lambda t: (t.since, t.root))
        del self.paused[oldest.root]
        self.last_resume = now
        return [Action("resume", oldest.root, oldest.label,
                       "memory pressure back to normal for %.0f s"
                       % (now - self.calm_since))]


def _also(why: str) -> str:
    return " (%s)" % why if why else ""
