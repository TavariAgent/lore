"""Many hands: what several players did is judged at once, and comes to what it would have come to one by one."""

import random
import threading
from dataclasses import astuple, fields, replace

import pytest

from world_base.world import confirm as judging
from world_base.world.actions import LOOK, blast, dig, walk
from world_base.world.body import TICKS, UNIT, Body
from world_base.world.confirm import BUNDLE, LocalPost, Packet, Server, enter
from world_base.world.ground import Ground
from world_base.world.life import Life
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.runner import Crew
from world_base.world.works import Work, settled

HEATH = 31020924928, 30463832064
LAND = Ground(2026)
DOWN = (0, 0, -LOOK)
NEAR = [0, 3, 6, 9, 12, 15]  # metres apart: a crowd
FAR = [0, 400, 800, 1200, 1600, 2000]  # and everybody by themselves


ALONE_AND_WITH_A_CREW = pytest.mark.parametrize("hands", [0, 3])


def work_with(monkeypatch, hands):
    crew = Crew(hands)
    monkeypatch.setattr(judging, "crew", lambda: crew)


def holes(ground):
    """Whoever dug one has it before the others, so the two sides have them in another order. That never matters: see test_field."""
    return {chunk: sorted(map(astuple, balls)) for chunk, balls in ground.field._removals.items()}


class Line:
    """Keeps what a player sends until everybody is heard at once, as `Host` does."""

    def __init__(self, table, number):
        self.table, self.honest = table, LocalPost(table.server, number, 0.0, lambda: table.now)

    def send(self, packet):
        self.table.sent.append(packet)

    def collect(self):
        return self.honest.collect()

    def __getattr__(self, name):
        return getattr(self.honest, name)


class Table:
    def __init__(self, places, dev=False):
        self.now, self.sent = 0.0, []
        self.server = Server(LAND.twin(), lambda: self.now, dev=dev)
        self.all = []
        for east in places:
            x, y = HEATH[0] + east * M, HEATH[1]
            me, link = enter(self.server, Body(x, y, LAND.height(x, y), grounded=True), LAND.twin(), 0.0, lambda: self.now)
            link._post = Line(self, link.number)
            self.all.append((me, link))

    def hear(self):
        sent, self.sent = self.sent, []
        return self.server.confirm_all(sent)

    def play(self, turns, seed):
        dice = random.Random(seed)
        for turn in range(turns):
            for _ in range(BUNDLE * dice.choice((1, 1, 3))):  # now and then the server is late, and everybody has sent several
                self.now += 1 / TICKS
                for n, (me, _) in enumerate(self.all):
                    if n % 3 == 0:
                        dig(me, *DOWN)
                    assert walk(me, dice.randint(-600, 600), dice.randint(-600, 600), 0, False, turn % 3 == 0, False, False)
            assert all(answer in (True, False) for answer in self.hear())
            for _, link in self.all:
                link.listen()

    def outcome(self):
        guests = [self.server.guests[link.number] for _, link in self.all]
        return [guest.person.state() for guest in guests], self.server._ground.field._removals


def test_it_comes_to_the_same(monkeypatch):
    came = []
    for many in (0, 1, 5):
        work_with(monkeypatch, many)
        table = Table(FAR)
        table.play(40, 3)
        assert not any(link.refused or table.server.guests[link.number].flags for _, link in table.all)
        came.append(table.outcome())
    assert came[0] == came[1] == came[2] and len(came[0][1]) > 5


@pytest.mark.parametrize("places", [NEAR, FAR], ids=["a crowd", "far apart"])
@ALONE_AND_WITH_A_CREW
def test_both_sides_agree_in_the_end(hands, monkeypatch, places):
    work_with(monkeypatch, hands)
    table = Table(places)
    table.play(40, 5)
    for _ in range(4):  # until all news has reached everybody
        table.now += BUNDLE / TICKS
        for me, link in table.all:
            for _ in range(BUNDLE):
                walk(me, 0, 0, 0, False, False, False, False)
            link.send()  # also what was left over
        table.hear()
        for _, link in table.all:
            link.listen()
    for me, link in table.all:
        guest = table.server.guests[link.number]
        assert not guest.flags and guest.refused == link.refused and guest.person.state() == me.state()
        assert holes(me.ground) == holes(table.server._ground)


@ALONE_AND_WITH_A_CREW
def test_a_liar_among_them_costs_nobody_else_anything(hands, monkeypatch):
    work_with(monkeypatch, hands)
    table = Table(FAR)
    table.play(3, 1)
    liar, his = table.all[2]
    liar.body.x += 30 * M
    table.play(3, 2)
    assert table.server.guests[his.number].flags == ["a different outcome"] and his.refused >= 1
    assert not any(link.refused for _, link in table.all if link is not his)


@ALONE_AND_WITH_A_CREW
def test_whoever_breaks_something_does_it_alone(hands, monkeypatch):
    work_with(monkeypatch, hands)
    def broken(who):
        raise KeyError("oh no")

    monkeypatch.setitem(judging.RULES, "break", broken)
    table = Table(FAR)
    for me, _ in table.all:
        for _ in range(BUNDLE):
            table.now += 1 / TICKS / len(table.all)
            walk(me, 0, UNIT, 0, False, False, False, False)
    bad = table.server.guests[table.all[1][1].number]
    table.sent[1] = Packet(table.sent[1].who, bad.last, 0, (("break", ()),), 0)
    answers = table.hear()
    assert isinstance(answers.pop(1), KeyError) and answers == [True] * 5


@ALONE_AND_WITH_A_CREW
def test_who_changes_the_world_without_having_said_so_is_judged_again(hands, monkeypatch):
    """`blast` is none of the calls that are known to, so it is found out on the way."""
    work_with(monkeypatch, hands)
    assert "blast" not in judging.DOES
    table = Table(NEAR, dev=True)
    for me, _ in table.all:
        assert blast(me, 10**7, *DOWN)
        for _ in range(BUNDLE):
            table.now += 1 / TICKS / len(table.all)
            walk(me, 0, 0, 0, False, False, False, False)
    first = {}
    for packet in table.sent:
        first.setdefault(packet.who, packet)
    table.sent = list(first.values())
    answers = table.hear()
    assert answers[0] is True and len(table.server.news) == sum(answer is True for answer in answers)


def test_no_two_near_each_other_dig_at_once():
    table = Table([0, 5, 500, 503, 1000])
    for me, _ in table.all[:4]:
        assert dig(me, *DOWN)
    for me, link in table.all:
        walk(me, 0, 0, 0, False, False, False, False)
        link.send()
    claims = [(n, table.server._claim(packet)) for n, packet in enumerate(table.sent)]
    rounds = []
    while claims:
        together, claims = table.server._apart(claims)
        rounds.append(sorted(n for n, _ in together))
    assert rounds == [[0, 2, 4], [1, 3]]


def test_a_crew_keeps_their_order_and_says_what_broke():
    crew, seen = Crew(4), set()

    def work(n):
        seen.add(threading.current_thread().name)
        if n % 40 == 39:
            raise ValueError(n)
        return sum(range(n * 50))

    assert crew.each(work, range(30)) == [sum(range(n * 50)) for n in range(30)]
    with pytest.raises(ValueError, match="^39$"):
        crew.each(work, range(200))
    assert crew.each(work, []) == [] and crew.each(work, [2]) == [4950]
    for _ in range(300):  # nobody is ever left waiting
        assert crew.each(abs, (-1, -2, -3)) == [1, 2, 3]
    assert len(seen) > 1


def test_what_a_seal_covers_is_all_of_a_life():
    table = Table([0])
    me = table.all[0][0]
    me.life = replace(me.life, **{part.name: n + 1000 for n, part in enumerate(fields(Life)) if type(getattr(me.life, part.name)) is int})
    assert me.state()[8:] == astuple(me.life)


def test_a_floor_is_known_again_after_every_change():
    ground, dice = LAND.twin(), random.Random(4)
    x, y, z = settled(*HEATH, LAND.height(*HEATH))
    for n in range(60):
        number = dice.randrange(1, 12)
        ground.works.put(number, None if number in ground.works.all else Work(number, dice.randrange(4), x + dice.randint(-3, 3) * M, y + dice.randint(-3, 3) * M, z + dice.randint(0, 2) * M, dice.randrange(4), 1, stands=True))
        plain = LAND.twin()
        for each, work in ground.works.all.items():
            plain.works.put(each, work)
        for _ in range(12):
            spot = x + dice.randint(-4 * M, 4 * M), y + dice.randint(-4 * M, 4 * M), z + dice.randint(0, 3 * M)
            assert ground.works.floor(*spot, M // 2, M // 3) == plain.works.floor(*spot, M // 2, M // 3)
            assert ground.works.bars(*spot, M // 2, 2 * M, M // 3) == plain.works.bars(*spot, M // 2, 2 * M, M // 3)
            assert ground.footing(*spot) == plain.footing(*spot)


def test_the_way_down_is_what_the_cells_say():
    from world_base.world.cells import CELL_BITS, SIDE, Removal, carve
    ground, dice = LAND.twin(), random.Random(6)
    top = LAND.height(*HEATH)
    for _ in range(25):
        ground.field.remove(Removal(HEATH[0] + dice.randint(-6, 6) * M, HEATH[1] + dice.randint(-6, 6) * M, top - dice.randint(0, 14) * M, dice.randint(M, 3 * M)))
    field = ground.field

    def gone(x, y, cell):
        chunk = x >> 14, y >> 14, cell >> 14 - CELL_BITS
        holes = field._holes(chunk)
        return bool(holes) and bool(carve(2026, chunk, holes)[0][x >> CELL_BITS & SIDE - 1, y >> CELL_BITS & SIDE - 1, cell & SIDE - 1])

    kinds = set()
    for _ in range(120):
        x, y, cell = HEATH[0] + dice.randint(-7 * M, 7 * M), HEATH[1] + dice.randint(-7 * M, 7 * M), (top >> CELL_BITS) - dice.randint(-2, 34)
        most = cell + dice.randint(0, 20)
        at, down = cell, gone(x, y, cell)
        while down and gone(x, y, at - 1) or not down and at < most and not gone(x, y, at + 1):
            at += -1 if down else 1
        assert field.rim(x, y, cell, most) == (at, down)
        kinds.add(down)
    assert kinds == {True, False}
