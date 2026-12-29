"""What the game leans on in Type Sister: certified once, a free passage after that, a fast lane, and nothing done that nobody wants."""

import inspect
import threading
import time
from concurrent.futures import CancelledError
from functools import partial

import numpy as np
import pytest

from engine_tools.type_sis import (JobEntry, LossMode, PoolTag, SemaphoreQueue, ViabilityError, base_table, certify, fire, fire_while, gc, peek,
                                   timer_tallies)
from engine_tools.type_sis.pools import FAST_RUN
from world_base.world.runner import SisterRunner, ensure_pool

type Maybe = int | None


@certify
def _sum(a: int, b: int = 1, *, note: str | None = None) -> int:
    return a + b


@certify
def _loose(a: "int | None", b: Maybe, c) -> bool:
    return a is None and b is None and c is None


@certify
def _forgetful(a: int = None) -> int:  # type: ignore[assignment]
    return 0


class _Smith:
    def __init__(self, by: int) -> None:
        self.by = by

    @certify(urgent=True)
    def forge(self, many: int) -> tuple[int, str]:
        return self.by * many, threading.current_thread().name


@certify(producer=True, consumer_key="test_sister.made", loss=LossMode.STATIC)
def _made(n: int) -> int:
    return n * n


def test_a_signature_is_read_once(monkeypatch):
    """And never again, unless something is None and one has to find out whether it may be."""
    def never(*_, **__):
        raise AssertionError("it was read again")
    monkeypatch.setattr(inspect.Signature, "bind", never)
    before = timer_tallies()["<module>._sum"].count if "<module>._sum" in timer_tallies() else 0
    assert [_sum(n, 2) for n in range(3)] == [2, 3, 4] and _sum(1, note="x") == 2
    assert timer_tallies()["<module>._sum"].count == before + 4  # it is still timed
    assert _sum(np.arange(3), np.arange(3)).tolist() == [0, 2, 4]  # an array is not asked whether it equals None


def test_none_is_still_caught_where_it_may_not_be():
    for wrong in (lambda: _sum(None), lambda: _sum(1, None), lambda: _sum(1, b=None), _forgetful):
        with pytest.raises(ViabilityError):
            wrong()
    assert _sum(1, 2, note=None) == 3 and _loose(None, None, None)
    with pytest.raises(TypeError):
        _sum()


def test_the_base_table_has_one_row_for_each():
    row = base_table()["_Smith.forge"]
    assert (row.urgent, row.pool, row.strict, row.name) == (True, None, {"many"}, "forge")
    with pytest.raises(TypeError):
        base_table()["_Smith.forge"] = row
    once = certify(lambda n: n)
    twice = certify(urgent=True)(once)
    assert twice.__passage__.fn is once.__passage__.fn and twice(3) == 3  # never the wrapper of a wrapper
    assert twice.__passage__.urgent and not once.__passage__.urgent


def test_a_fired_job_is_not_waited_for():
    ensure_pool()
    held = threading.Event()
    slow = certify(lambda: held.wait(10))
    began = time.perf_counter()
    future = fire(slow)
    assert time.perf_counter() - began < 1 and not future.done()
    held.set()
    assert future.result(10) is True
    made, where = fire(_Smith(3).forge, 4).result(10)
    assert made == 12 and where.startswith("I-worker")
    assert fire(partial(_Smith(3).forge, many=5)).result(10)[0] == 15
    gc("test_sister.made")
    assert fire(_made, 7).result(10) == 49 and peek("test_sister.made") == 49  # its chain hears of it all the same
    with pytest.raises(TypeError, match="not certified"):
        fire(len, "abc")
    with pytest.raises(ZeroDivisionError):
        fire(certify(lambda: 1 // 0)).result(10)


def test_the_fast_lane_goes_first_and_starves_nobody():
    line = SemaphoreQueue()
    for n in range(4):
        line.put(JobEntry(fn=len, method=f"land {n}"))
    for n in range(8):
        line.put(JobEntry(fn=len, method=f"prop {n}", urgent=True))
    assert len(line) == 12
    came = [line.get_nowait().method for _ in range(12)]
    assert came[:FAST_RUN] == ["prop 0", "prop 1", "prop 2"] and came[FAST_RUN] == "land 0" and came[2 * FAST_RUN + 1] == "land 1"
    assert sorted(came) == sorted([f"land {n}" for n in range(4)] + [f"prop {n}" for n in range(8)]) and line.get_nowait() is None
    assert [each for each in came if each[0] == "p"] == [f"prop {n}" for n in range(8)]


def test_what_nobody_wants_is_never_begun():
    ensure_pool()
    ran = []
    note = certify(lambda n: ran.append(n))
    gone = fire_while(lambda: False, note, 1)
    with pytest.raises(CancelledError):
        gone.result(10)
    fire_while(lambda: True, note, 2).result(10)
    assert ran == [2]
    runner = SisterRunner("test")
    runner.submit(partial(note, 3), lambda: False)
    runner.submit(partial(note, 4), lambda: True)
    came, end = [], time.monotonic() + 10
    while runner._futures and time.monotonic() < end:
        came += runner.drain()
    assert came == [None] and ran == [2, 4]  # the other one leaves nothing behind, and nothing waits for it


def test_a_runner_sends_a_job_by_its_row(monkeypatch):
    sent = []
    monkeypatch.setattr("world_base.world.runner.PoolRegistry.submit", lambda _, entry: sent.append(entry))
    smith = _Smith(2)
    runner = SisterRunner("grow")
    runner.submit(partial(smith.forge, 5))
    runner.submit(lambda: 1)
    first, second = sent
    assert first.fn is _Smith.forge.__passage__.fn and first.args == (smith, 5) and first.urgent and first.pool_tag == PoolTag.I
    assert (first.owner, first.method) == ("World", "grow") and not second.urgent  # what was never certified goes as it always did


def test_the_games_jobs_are_certified():
    from world_base.world import caves, field, fog, nests, plots, stream
    from world_base.world.ground import Ground
    rows = [each.__passage__ for each in (stream._made, field._build, fog.standing, nests.survey, Ground.scout, caves._find, plots.find)]
    assert [row.name for row in rows if row.urgent] == ["_find", "find"]


def test_plots_behind_us_make_room_at_once():
    """At thousands of km/h what was asked for is soon nobody's, and must not keep what is ahead from being asked."""
    from world_base.tests.test_plants import HOME
    from world_base.view.woods import PLOT_M, Woods
    from world_base.world.ground import Ground
    from world_base.world.ring import STEPS_PER_M

    asked = []

    class Never:
        def submit(self, what, wanted=None):
            asked.append((what.args[1], wanted))

        def drain(self):
            return []
    woods = Woods.__new__(Woods)
    woods._ground = woods._nature = Ground(2026)
    woods._jobs, woods._plots, woods._asked = Never(), {}, set()
    woods._stale, woods._resettled, woods._anchor, woods._gathered = False, False, HOME, time.perf_counter() + 1e6
    woods.update(*HOME, 100, set(), 500)
    first = set(woods._asked)
    woods.update(*HOME, 100, set(), 500)
    assert [what[0] for what, _ in asked] == [False] * 6 + [True] * 3  # trees do not wait for what lies in the walls below
    assert len(first) == 9 and woods._asked == first and all(wanted() for _, wanted in asked)
    woods.update(HOME[0] + int(40 * PLOT_M) * STEPS_PER_M, HOME[1], 100, set(), 500)
    assert len(woods._asked) == 9 and not woods._asked & first and [wanted() for _, wanted in asked] == [False] * 9 + [True] * 9
