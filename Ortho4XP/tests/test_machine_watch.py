"""The machine watch (2026-12-09 incident; owner 05:20:38Z: "you're just
supposed to monitor memory pressure"): lane and command-line trees are
paused newest first under strain, resumed oldest first when it passes,
ended (SIGTERM) only when every one is paused and the strain is terminal;
the app, X-Plane and the watch itself are never touched; orphaned dev
workers are reaped.  Synthetic pressure and process tables throughout —
no test creates memory pressure; one test stops and continues a sleeping
child of its own."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import O4_Machine_Jobs as JOBS  # noqa: E402
import O4_Machine_Memory as MEM  # noqa: E402
import O4_Machine_Shed as SHED  # noqa: E402
import O4_Machine_Slots as SLOTS  # noqa: E402
import O4_Machine_Trees as TREES  # noqa: E402
import O4_Machine_Watch as WATCH  # noqa: E402
from auto_patch_v2.airport import pool as POOL  # noqa: E402

P = TREES.Proc
#: the watch is off on Windows (no SIGSTOP, no SIGCONT): its signals' tests
posix = pytest.mark.skipif(sys.platform == "win32",
                           reason="the machine watch is off on Windows")
SPAWN = "/venv/bin/python -c from multiprocessing.spawn import spawn_main; " \
        "spawn_main(tracker_fd=5, pipe_handle=7) --multiprocessing-fork"


def rec(pid, role="lane", label=None, since=100.0):
    return {"pid": pid, "role": role, "label": label or "lane %d" % pid,
            "since": since, "session": "s%d" % pid, "gb": 4.0}


#: a machine: a lane job 100 (pool workers 101, 102; its pool's own
#: record), a later lane job 200 (worker 201), the app's engine 300 (worker
#: 301) whose child is a lane harness 310 (its own lane record), X-Plane
#: 400 started under the lane job 200, and the watch 500 under lane 100
MACHINE = [
    P(1, 0, args="/sbin/launchd"),
    P(100, 50, 4 << 20, args="python replay.py"),
    P(101, 100, 2 << 20, args=SPAWN), P(102, 100, 2 << 20, args=SPAWN),
    P(200, 60, 3 << 20, args="python -m pytest"),
    P(201, 200, 1 << 20, args="python -c execnet"),
    P(300, 70, 5 << 20, args="Ortho4XP engine"),
    P(301, 300, 2 << 20, args=SPAWN), P(310, 301, 1 << 20, args="python harness"),
    P(400, 200, 30 << 20, args="/Applications/X-Plane 12/X-Plane"),
    P(500, 100, 1 << 10, args="python O4_Machine_Watch.py --daemon"),
]
RECORDS = [rec(100, since=100.0), rec(100, "cli", "pool", since=150.0),
           rec(200, "cli", "pytest", since=200.0),
           rec(300, "app", "app build", since=50.0), rec(310, since=300.0)]


@pytest.fixture(autouse=True)
def xplane(monkeypatch):
    """X-Plane is a name again here (the suite blanks the ledger's set so
    a running X-Plane never sways a test; this machine's X-Plane is 400)."""
    monkeypatch.setattr(MEM, "XPLANE_NAMES", frozenset({"X-Plane"}))


# -- the trees ----------------------------------------------------------------

def test_lane_trees_are_dev_reservations_with_their_descendants():
    trees = TREES.lane_trees(RECORDS, MACHINE, protect={500})
    assert [(t.root, t.members) for t in trees] == [
        (100, (100, 101, 102)), (200, (200, 201))]
    assert trees[0].label == "lane 100" and trees[0].since == 100.0
    assert trees[0].gb == pytest.approx(8.0)


def test_the_app_xplane_and_the_watch_are_never_in_a_tree():
    members = {m for t in TREES.lane_trees(RECORDS, MACHINE, protect={500})
               for m in t.members}
    assert not members & {300, 301, 310, 400, 500, 1, 50, 60, 70}


def test_a_dead_records_pid_makes_no_tree():
    assert TREES.lane_trees([rec(999)], MACHINE) == []


def test_orphaned_dev_workers_are_found_and_nothing_else():
    procs = [P(601, 1, args=SPAWN), P(602, 1, args=SPAWN),
             P(603, 1, args=SPAWN), P(604, 1, args="python nohup_job.py"),
             P(605, 1, args="python -c from multiprocessing.resource_tracker "
                            "import main;main(5)"),
             P(606, 77, args=SPAWN)]
    env = {602: "x O4_MEMORY_SESSION=s1-2 O4_MEMORY_ROLE=lane",
           603: "x O4_MEMORY_SESSION=s1-2 O4_MEMORY_ROLE=app"}
    found = TREES.orphan_workers(procs, seen={601},
                                 environment_of=lambda pid: env.get(pid, ""))
    assert [p.pid for p in found] == [601, 602]


def test_the_listing_reads_this_process():
    if sys.platform == "win32":
        pytest.skip("no ps")
    me = [p for p in TREES.read() if p.pid == os.getpid()]
    assert me and me[0].ppid == os.getppid() and not me[0].stopped


# -- the policy ---------------------------------------------------------------

T = TREES.Tree


def two_trees():
    return [T(100, "old", 100.0, (100, 101)), T(200, "new", 200.0, (200,))]


def kinds(actions):
    return [(a.kind, a.root) for a in actions]


def test_warn_pauses_the_newest_then_one_more_each_settle():
    policy, trees = SHED.Policy(), two_trees()
    assert kinds(policy.step(0.0, "warn", False, trees)) == [("pause", 200)]
    assert policy.step(10.0, "warn", False, trees) == []
    assert kinds(policy.step(15.0, "warn", False, trees)) == [("pause", 100)]


def test_critical_pauses_every_running_tree_at_once():
    policy = SHED.Policy()
    assert kinds(policy.step(0.0, "critical", False, two_trees())) == [
        ("pause", 200), ("pause", 100)]


def test_lasting_strain_with_no_lane_job_does_nothing():
    """The watch crashed here: max() of no trees, at terminal critical."""
    policy = SHED.Policy()
    assert policy.step(0.0, "critical", True, []) == []
    assert policy.step(9999.0, "critical", True, []) == []
    assert kinds(policy.step(10000.0, "critical", False, two_trees())) == [
        ("pause", 200), ("pause", 100)]


def test_calm_resumes_the_oldest_first_one_per_settle():
    policy, trees = SHED.Policy(), two_trees()
    policy.step(0.0, "critical", False, trees)
    assert policy.step(1.0, "normal", False, trees) == []
    assert policy.step(30.0, "normal", False, trees) == []
    assert kinds(policy.step(31.0, "normal", False, trees)) == [("resume", 100)]
    assert policy.step(40.0, "normal", False, trees) == []
    assert kinds(policy.step(46.0, "normal", False, trees)) == [("resume", 200)]


def test_a_renewed_strain_restarts_the_calm():
    policy, trees = SHED.Policy(), two_trees()
    policy.step(0.0, "critical", False, trees)
    policy.step(1.0, "normal", False, trees)
    policy.step(20.0, "warn", False, trees)
    assert policy.step(35.0, "normal", False, trees) == []
    assert kinds(policy.step(65.0, "normal", False, trees)) == [("resume", 100)]


def test_terminal_strain_with_every_tree_paused_ends_the_newest():
    policy, trees = SHED.Policy(), two_trees()
    policy.step(0.0, "critical", True, trees)
    assert policy.step(10.0, "critical", True, trees) == []
    ended = policy.step(30.0, "critical", True, trees)
    assert kinds(ended) == [("terminate", 200)] and "paused" in ended[0].why
    assert policy.step(40.0, "critical", True, trees[:1]) == []
    assert kinds(policy.step(46.0, "critical", True, trees[:1])) == [
        ("terminate", 100)]


def test_critical_that_is_not_terminal_never_ends_a_job():
    policy, trees = SHED.Policy(), two_trees()
    for t in range(0, 600, 5):
        assert all(a.kind == "pause"
                   for a in policy.step(float(t), "critical", False, trees))


def test_a_stuck_warn_lets_the_oldest_run_alone_and_keeps_it_running():
    policy, trees = SHED.Policy(), two_trees()
    policy.step(0.0, "warn", False, trees)
    policy.step(15.0, "warn", False, trees)
    assert policy.step(100.0, "warn", False, trees) == []
    assert policy.step(219.0, "warn", False, trees) == []
    ran = policy.step(220.0, "warn", False, trees)
    assert kinds(ran) == [("resume", 100)] and "alone" in ran[0].why
    assert policy.step(400.0, "warn", False, trees) == []
    assert kinds(policy.step(401.0, "critical", False, trees)) == [("pause", 100)]


def test_a_tree_that_ends_while_paused_is_forgotten():
    policy, trees = SHED.Policy(), two_trees()
    policy.step(0.0, "critical", False, trees)
    policy.step(1.0, "critical", False, trees[:1])
    assert list(policy.paused) == [100]


# -- the watch ----------------------------------------------------------------

class Machine:
    """A fake machine for :class:`O4_Machine_Watch.Watch`."""

    def __init__(self, procs, records, level="normal", terminal=False):
        self.procs, self.records = list(procs), list(records)
        self.level, self.terminal = level, terminal
        self.signals, self.environment = [], {}
        self.born = {p.pid: 1000 + p.pid for p in procs}

    def watch(self, protect=frozenset({500})):
        return WATCH.Watch(
            read=lambda: self.procs, records=lambda: self.records,
            strain_of=lambda: (self.level, self.terminal, "test strain"),
            kill=lambda pid, sig: self.signals.append((pid, sig)),
            environment_of=lambda pid: self.environment.get(pid, ""),
            identity=self.identity, protect=protect,
            say=lambda line: None, sleep=lambda s: None)

    def identity(self, pid):
        """A running process's start; ``None`` once it is gone."""
        return (self.born.get(pid)
                if any(p.pid == pid for p in self.procs) else None)

    def sent(self, sig):
        return sorted({pid for pid, s in self.signals if s == sig})


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    monkeypatch.setenv(MEM.ENV_DIR, str(tmp_path))
    return tmp_path


@posix
def test_the_watch_pauses_whole_trees_and_says_so(ledger):
    machine = Machine(MACHINE, RECORDS, level="warn")
    watch = machine.watch()
    assert watch.tick(0.0)
    assert machine.sent(signal.SIGSTOP) == [200, 201]
    watch.tick(16.0)
    assert machine.sent(signal.SIGSTOP) == [100, 101, 102, 200, 201]
    watch.tick(32.0)
    assert machine.sent(signal.SIGSTOP) == [100, 101, 102, 200, 201]
    lines, cursor = WATCH.news(0)
    assert len(lines) == 2 and lines[0].startswith("Machine watch: paused pytest")
    assert WATCH._read_json(WATCH._notice_path(200))["why"].startswith(
        "memory pressure warn")
    assert set(WATCH._read_json(str(ledger / "watch-state.json"))["paused"]) == {
        "100", "200"}


@posix
def test_the_watch_resumes_and_the_job_hears_it(ledger, monkeypatch, capfd):
    machine = Machine(MACHINE, RECORDS, level="critical")
    watch = machine.watch()
    watch.tick(0.0)
    machine.level, machine.signals = "normal", []
    for t in (1.0, 31.0):
        watch.tick(t)
    assert machine.sent(signal.SIGCONT) == [100, 101, 102]
    monkeypatch.setattr(os, "getpid", lambda: 100)
    WATCH._on_continue(signal.SIGCONT, None)
    err = capfd.readouterr().err
    assert "this job was paused" in err and "back to normal" in err
    assert not os.path.exists(WATCH._notice_path(100))


@posix
def test_a_tree_is_never_left_stopped_holding_the_admission_lock(ledger):
    machine = Machine(MACHINE, RECORDS, level="warn")
    free = iter([False, False, True])
    watch = WATCH.Watch(
        read=lambda: machine.procs, records=lambda: machine.records,
        strain_of=lambda: ("warn", False, ""),
        kill=lambda pid, sig: machine.signals.append((pid, sig)),
        identity=machine.identity, protect={500},
        say=lambda line: None, sleep=lambda s: None,
        admission_free=lambda: next(free))
    watch.tick(0.0)
    assert [s for p, s in machine.signals if p == 200] == [
        signal.SIGSTOP, signal.SIGCONT, signal.SIGSTOP, signal.SIGCONT,
        signal.SIGSTOP]


@posix
def test_a_recycled_pid_is_never_signalled(ledger):
    machine = Machine(MACHINE, RECORDS, level="critical")
    watch = machine.watch()
    watch.tick(0.0)
    machine.procs = [P(101, 77, args="somebody else") if p.pid == 101 else p
                     for p in machine.procs]
    machine.born[101] = 9               # 101 left; its pid is another's now
    machine.level, machine.signals = "normal", []
    watch.tick(1.0)
    watch.tick(31.0)
    assert machine.sent(signal.SIGCONT) == [100, 102]


def _stopped(procs, pids):
    return [P(p.pid, p.ppid, p.rss_kib, p.pid in pids, p.args) for p in procs]


@posix
def test_a_process_born_in_a_paused_tree_is_stopped_too(ledger):
    machine = Machine(MACHINE, RECORDS, level="critical")
    watch = machine.watch()
    watch.tick(0.0)
    machine.procs = _stopped(machine.procs, {100, 101, 102, 200, 201}) + [
        P(103, 100, args=SPAWN)]
    machine.born[103] = 1103
    machine.signals = []
    watch.tick(5.0)
    assert machine.sent(signal.SIGSTOP) == [103]


@posix
def test_the_end_wakes_the_job_to_say_why_then_terms_it(ledger):
    machine = Machine(MACHINE, RECORDS, level="critical", terminal=True)
    watch = machine.watch()
    watch.tick(0.0)
    machine.procs = _stopped(machine.procs, {100, 101, 102, 200, 201})
    watch.tick(25.0)
    machine.signals = []
    watch.tick(46.0)
    sent = machine.signals
    assert sent.index((200, signal.SIGCONT)) < sent.index((200, signal.SIGTERM))
    assert machine.sent(signal.SIGTERM) == [200, 201]
    assert not any(s == signal.SIGKILL for _, s in sent)
    assert "terminated_at" in WATCH._read_json(WATCH._notice_path(200))


@posix
def test_what_is_left_of_a_job_that_ends_while_paused_continues(ledger):
    machine = Machine(MACHINE, RECORDS, level="critical")
    watch = machine.watch()
    watch.tick(0.0)
    machine.records = [r for r in machine.records if r["pid"] != 200]
    machine.procs = [P(201, 1, args="Triangle4XP") if p.pid == 201 else p
                     for p in machine.procs if p.pid != 200]
    machine.signals = []
    watch.tick(5.0)
    assert machine.sent(signal.SIGCONT) == [201]
    assert list(watch.paused) == [100]


@posix
def test_orphaned_dev_workers_are_reaped(ledger):
    machine = Machine(MACHINE, RECORDS)
    watch = machine.watch()
    watch.tick(0.0)                     # 101 seen in lane job 100's tree
    machine.procs = [p for p in machine.procs if p.pid not in (100, 102)]
    machine.procs = [P(101, 1, 2 << 20, args=SPAWN) if p.pid == 101 else p
                     for p in machine.procs] + [P(700, 1, args=SPAWN),
                                                P(701, 1, args=SPAWN)]
    machine.environment = {700: "O4_MEMORY_SESSION=s9-9 O4_MEMORY_ROLE=cli",
                           701: "O4_MEMORY_SESSION=s9-9 O4_MEMORY_ROLE=app"}
    watch.tick(15.0)
    assert machine.sent(signal.SIGTERM) == [101, 700]
    assert any("orphaned" in line for line in WATCH.news(0)[0])


@posix
def test_the_daemon_leaves_when_there_is_nothing_to_watch(ledger):
    watch = Machine([P(1, 0)], []).watch()
    assert watch.tick(0.0) and watch.tick(200.0)
    assert not watch.tick(301.0)


def test_news_starts_at_the_newest_event(ledger):
    assert WATCH.news(None) == ([], 0)
    WATCH._append_event("one")
    lines, cursor = WATCH.news(None)
    assert lines == [] and cursor == 1
    WATCH._append_event("two")
    assert WATCH.news(cursor) == (["two"], 2)


@posix
def test_a_real_child_is_stopped_and_continued(ledger):
    """The one test with real signals: a sleeping child of this test."""
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        machine = Machine([], [rec(child.pid)], level="warn")
        watch = WATCH.Watch(
            read=TREES.read, records=lambda: machine.records,
            strain_of=lambda: (machine.level, False, ""),
            protect={os.getpid()}, say=lambda line: None)
        watch.tick(0.0)
        assert _state(child.pid).startswith("T")
        machine.level = "normal"
        watch.tick(1.0)
        watch.tick(40.0)
        assert not _state(child.pid).startswith("T")
    finally:
        child.kill()
        child.wait()


def _state(pid):
    time.sleep(0.2)
    return subprocess.run(["ps", "-o", "stat=", "-p", str(pid)],
                          stdout=subprocess.PIPE, text=True).stdout.strip()


# -- starting it, and the jobs' side -----------------------------------------

@pytest.fixture
def launches(ledger, monkeypatch):
    monkeypatch.setattr(os, "environ", os.environ.copy())
    monkeypatch.delenv(WATCH.ENV_OFF, raising=False)
    monkeypatch.delenv(MEM.ENV_ROLE, raising=False)
    monkeypatch.setattr(WATCH, "_LAUNCHED", [float("-inf")])
    calls = []
    monkeypatch.setattr(WATCH.subprocess, "Popen",
                        lambda argv, **kw: calls.append((argv, kw)))
    return calls


@posix
def test_a_dev_reservation_starts_the_watch(launches):
    WATCH.ensure_running()
    assert len(launches) == 1 and launches[0][0][-1] == "--daemon"
    assert not any(k.startswith("O4_MEMORY_") for k in launches[0][1]["env"])
    WATCH.ensure_running()                   # once per launch_every_s
    assert len(launches) == 1


@posix
def test_no_watch_is_started_while_one_runs(launches):
    fd = WATCH._hold_lock()
    try:
        WATCH.ensure_running()
    finally:
        os.close(fd)
    assert launches == []


@pytest.mark.parametrize("env", [{WATCH.ENV_OFF: "0"}, {MEM.ENV_ROLE: "app"}])
def test_the_app_and_the_suite_start_no_watch(launches, monkeypatch, env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    WATCH.ensure_running()
    assert launches == []


@pytest.fixture
def library(monkeypatch):
    monkeypatch.setattr(os, "environ", os.environ.copy())
    for k in (JOBS.ENV_ADMITTED, SLOTS.ENV_UNGATED, SLOTS.ENV_DIR,
              SLOTS.ENV_BUILD_WORKER, MEM.ENV_STEP_RESERVED, MEM.ENV_ROLE):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(JOBS, "_LIBRARY", [])
    calls = []
    monkeypatch.setattr(JOBS, "admit_process",
                        lambda kind, subject="", **kw: calls.append((kind, subject)) or 10.0)
    return calls


def test_a_script_that_opens_a_pool_is_admitted_once(library):
    JOBS.admit_library()
    JOBS.admit_library()
    assert library == [("library", JOBS._script())]


@pytest.mark.parametrize("env", [JOBS.ENV_ADMITTED, SLOTS.ENV_UNGATED,
                                 SLOTS.ENV_DIR, SLOTS.ENV_BUILD_WORKER,
                                 MEM.ENV_STEP_RESERVED])
def test_a_covered_process_is_not_admitted_again(library, monkeypatch, env):
    monkeypatch.setenv(env, "1")
    JOBS.admit_library()
    assert library == []


def test_the_app_is_not_admitted_as_a_library(library, monkeypatch):
    monkeypatch.setenv(MEM.ENV_ROLE, "app")
    JOBS.admit_library()
    assert library == []


def test_a_spawn_worker_re_running_a_script_stops(library, monkeypatch, capfd):
    import multiprocessing
    monkeypatch.setattr(multiprocessing.current_process(), "_inheriting",
                        True, raising=False)
    with pytest.raises(SystemExit):
        JOBS.admit_library()
    assert "re-ran" in capfd.readouterr().err and library == []


def test_a_worker_peak_record_falls_slowly_and_rises_at_once(tmp_path, monkeypatch):
    monkeypatch.setenv(JOBS.ENV_PEAKS, str(tmp_path / "peaks.json"))
    JOBS._record_worker_peak("suite-worker", 2.5)
    JOBS._record_worker_peak("suite-worker", 0.4)
    assert JOBS._read_peaks()["suite-worker"] == pytest.approx(2.375, abs=0.01)
    JOBS._record_worker_peak("suite-worker", 3.0)
    assert JOBS._read_peaks()["suite-worker"] == 3.0
    assert JOBS._estimate_gigabytes("suite-worker") == pytest.approx(3.45)


def test_a_paused_pool_is_no_stalled_pool():
    now = time.monotonic()
    last, woke = POOL._unpaused(now - 5.0, now - 1.0)
    assert last == pytest.approx(now - 5.0, abs=0.1)
    last, woke = POOL._unpaused(now - 1000.0, now - 990.0)
    assert now - last == pytest.approx(11.0, abs=0.5)


@posix
def test_the_watch_runs_from_the_ledger_not_the_starting_tree(launches):
    """A daemon started from a lane worktree pinned it (``down`` refused).
    Its script is the staged copy, and it moves there itself (``run``):
    a ``cwd=`` would make CPython fork, not posix_spawn (#2259)."""
    WATCH.ensure_running()
    argv, kw = launches[0]
    home = os.path.join(MEM.ledger_dir(), "daemon-src")
    assert "cwd" not in kw and kw["close_fds"] is False
    assert argv[1] == os.path.join(home, "O4_Machine_Watch.py")
    assert os.path.isfile(os.path.join(home, "O4_Machine_Shed.py"))
