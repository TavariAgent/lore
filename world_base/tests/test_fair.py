"""Nobody, however mad, takes the server away from the others."""

import socket
import time
from dataclasses import replace

from world_base.host import open_host
from world_base.tests.test_confirm import LAND, Table
from world_base.tests.test_things import give, quiet, settle
from world_base.tests.test_wagons import HAND, build, other
from world_base.world import grass, net, things, web
from world_base.world.actions import walk
from world_base.world.body import Body
from world_base.world.cells import Removal
from world_base.world.confirm import REMEMBERS, SEEN_FAR, News, Packet, Say
from world_base.world.crafts import _beside, gather, keep, mow
from world_base.world.net import FROM_SERVERS, Pipe, Pulse, entering
from world_base.world.plants import CELL_BITS
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.works import BY_NAME, Mark, Work

FAR = 9**9


class Hall:
    """A server and its players in one thread, so that every step can be looked at."""

    def __init__(self):
        self.host = open_host(bind="127.0.0.1", port=0, most=20, keep=False, homes=False)
        self.said = []
        self.host.log = self.said.append

    def coming(self, name):
        return entering(Pipe(socket.create_connection(("127.0.0.1", self.host.port)), FROM_SERVERS), name, name.encode().ljust(32), LAND.twin())

    def let_in(self, name):
        steps = self.coming(name)
        while True:
            try:
                next(steps)
            except StopIteration as done:
                return done.value
            self.host.step(0)

    def visitor(self, name):
        return next(each for each in self.host.visitors if each.name == name)

    def close(self):
        self.host.close()
        self.host.server.close()


def seconds(rule):
    began = time.perf_counter()
    rule()
    return time.perf_counter() - began


def test_all_that_grows_in_reach_is_beside():
    """What is too far off is told by its name alone, so that check must never say no where the old one said yes."""
    table = Table()
    who, _ = table.sit()
    settle(table, who)
    ground, body, seen = who.ground, who.body, 0
    everything = [plant for i in range(-1, 2) for j in range(-1, 2) for plant in ground.grown((body.x >> 17) + i, (body.y >> 17) + j).values()]
    everything += list(ground.veins(body.x >> 17, body.y >> 17).values())
    for plant in everything:
        for east, north in ((-4, -4), (4, 4), (4, -4), (-4, 4)):
            body.x, body.y = plant.x + east * M, plant.y + north * M
            assert _beside(who, *plant.name[:2], CELL_BITS)
            seen += 1
    assert seen > 1000
    x, y = body.x, body.y
    for i in range(-3, 4):
        for j in range(-3, 4):
            at = (x >> grass.BITS) + i, (y >> grass.BITS) + j
            if max(abs((at[0] << grass.BITS) + M - x), abs((at[1] << grass.BITS) + M - y)) <= 4 * M:
                assert _beside(who, *at, grass.BITS)


def test_nobody_has_the_far_side_of_the_planet_worked_out(monkeypatch):
    table = Table()
    who, _ = table.sit()
    settle(table, who)
    monkeypatch.setattr(type(who.ground), "plant", lambda *_: 1 / 0)
    monkeypatch.setattr(type(who.ground), "height", lambda *_: 1 / 0)
    for across, along in ((0, 0), (90_000, 70_000), (FAR, -FAR), (1 << 31, 0), ((who.body.x >> CELL_BITS) + 9, who.body.y >> CELL_BITS)):
        assert not gather(who, across, along, 1) and not mow(who, across, along)


def test_a_chest_that_is_filled_over_and_over_is_told_now_and_then():
    table = Table()
    who, _ = table.sit()
    friend = other(table, who)
    settle(table, who)
    chest = Work(77, BY_NAME["chest"], who.body.x, who.body.y, who.body.z, 0, who.mark, stands=True)
    for ground in (table.server._ground, who.ground, friend.ground):
        ground.apply(Mark(77, chest, None))
    give(table, who, (things.PLANK, 90))
    settle(table, who)
    guest, saved = table.guest(friend.link), []
    was, began = guest.next, table.now
    for n in range(80):
        assert keep(who, 77, things.PLANK, 1)
        if n % 2:
            assert keep(who, 77, things.PLANK, -1)
        who.link.send()
        table.pass_time(who, friend, ticks=1)
    marks = [news for news in guest.told if news.number >= was and isinstance(news.what, Mark)]
    assert 2 < len(marks) <= (table.now - began) * 16 + 2
    settle(table, who)
    quiet(table, friend)
    left = things.count(who.ground.works.all[77].bag, things.PLANK)
    assert left == 40 == things.count(friend.ground.works.all[77].bag, things.PLANK) == things.count(table.server._ground.works.all[77].bag, things.PLANK)
    assert not who.link.refused and not table.server._held


def test_a_cart_far_away_is_told_once_a_second_and_ends_where_it_is():
    from world_base.tests.test_rides import EAST, pass_time
    from world_base.world.crafts import drag
    table = Table()
    who, _ = table.sit()
    settle(table, who)
    number = build(table, who, HAND)
    near = other(table, who)
    away, _ = table.sit(east=5000 * M)
    settle(table, who)
    quiet(table, near), quiet(table, away)
    before = [table.guest(each.link).next for each in (near, away)]
    assert drag(who, number)
    pass_time(table, who, 6, EAST)
    heard = [table.guest(each.link).next - was for each, was in zip((near, away), before, strict=True)]
    assert heard[0] > 20 and 3 <= heard[1] <= 8
    drag(who, 0)
    settle(table, who)
    for each in (near, away):
        quiet(table, each)
        assert each.ground.works.all[number] == table.server._ground.works.all[number]


def test_old_news_is_forgotten_and_the_numbers_go_on():
    table = Table()
    who, link = table.sit()
    settle(table, who)
    guest = table.guest(link)
    was = guest.next
    for n in range(3 * REMEMBERS):
        guest.hear(Removal(who.body.x + 90_000 * M, who.body.y, n, 1))
    assert len(guest.told) <= REMEMBERS and guest.next == was + 3 * REMEMBERS
    assert [news.number for news in guest.told] == list(range(guest.forgotten + 1, guest.next))
    packet = Packet(link.number, guest.last, 0, (), 0)
    assert table.server._upset(packet, who.body)  # who knows what it was
    assert not table.server._upset(replace(packet, seen=guest.next - 1), who.body)


def test_whoever_takes_too_much_time_waits_and_the_others_do_not(monkeypatch):
    hall = Hall()
    (mad, wild), (calm, link) = hall.let_in("Mad"), hall.let_in("Calm")
    judge, took = hall.host.server._wrong, []

    def slow(guest, packet, started):
        if guest.name == "Mad":
            took.append(1)
            time.sleep(0.02)
        return judge(guest, packet, started)
    monkeypatch.setattr(hall.host.server, "_wrong", slow)
    for each in hall.host.visitors:
        each.spent = 0.0
    began, sent, was = time.perf_counter(), 0, link.confirmed
    while (now := time.perf_counter() - began) < 3:
        while sent < now * 64:
            sent += 1
            walk(calm, 0, 0, 0, False, False, False, False)
            walk(mad, 0, 0, 0, False, False, False, False)
            wild.send()
        hall.host.step(0)
        link.listen()
    assert 8 <= len(took) < 45  # sixty a second is what they ask for, and a tenth of our time is five
    assert link.confirmed - was >= 20 and not link.refused and hall.visitor("Mad").spent > 0.1
    hall.close()


def test_frames_around_nothing_do_not_keep_us_for_good():
    class Endless:
        def __init__(self):
            self.gave = 0

        def recv(self, most):
            self.gave += most
            assert self.gave < 1 << 22
            return b"\x82\x80abcd" * (most // 6)

        def send(self, data):
            return len(data)

        def close(self):
            pass
    pipe = Pipe(Endless(), net.FROM_PLAYERS)
    pipe.talk(web.Talk(False, 1 << 18))
    assert pipe.read(at_once=net.GULP) == [] and pipe.wire.gave <= 2 * net.GULP


def test_what_goes_wrong_in_the_world_does_not_end_it(monkeypatch):
    hall = Hall()
    who, link = hall.let_in("Anna")
    monkeypatch.setattr(hall.host.server, "live", lambda: 1 / 0)
    for _ in range(5):
        hall.host.step(0)
    assert sum("Something is wrong with the world: ZeroDivisionError" in line for line in hall.said) == 1  # said once, and not at every step
    monkeypatch.undo()
    hall.host.server.guests[link.number].post += [object(), News(1, Removal(1, 2, 3, 4))]
    hall.host.step(0)
    assert any("Something is wrong with object" in line for line in hall.said) and len(hall.host.server.guests) == 1
    hall.close()


def test_a_welcome_larger_than_one_read_still_comes_in():
    """Everything that stands in the world is in one frame. With enough of it, nobody could come in any more."""
    hall = Hall()
    works, kind = hall.host.server._ground.works, BY_NAME["block"]
    for n in range(45_000):
        x, y = (n * 7919) % 4_000_003, (n * 104_729) % 3_999_971
        works.put(10**15 + n * 1_234_577 % 10**14, Work(10**15 + n * 1_234_577 % 10**14, kind, x, y, n * 31 % 9973, n % 4, n * 6_700_417 % 2**46, stands=True, hurt=n % 97))
    told = hall.host.server.built()
    largest = []
    send = Pipe.send_body
    Pipe.send_body = lambda self, body: (largest.append(len(body)), send(self, body))[1]
    try:
        who, _ = hall.let_in("Anna")
        first = largest[:]
        hall.let_in("Bob")
    finally:
        Pipe.send_body = send
    assert max(first) > 1 << 20 and {work.number for work in told} <= who.ground.works.all.keys()
    assert len(hall.host._pieces) <= len(told) + 1000
    hall.close()


def test_those_who_come_in_take_turns():
    hall = Hall()
    hall.let_in("Anna")
    hall.host._next = time.monotonic() + 0.3
    steps, began = hall.coming("Bob"), time.monotonic()
    while len(hall.host.server.guests) < 2:
        next(steps, None)
        hall.host.step(0)
        assert time.monotonic() - began < 5
    assert time.monotonic() - began > 0.25
    hall.close()


def test_a_server_that_cannot_keep_up_listens_longer_instead_of_falling_behind_for_good(monkeypatch):
    """With a set time for listening, whatever it left was more each time, and an answer took ten seconds."""
    hall = Hall()
    crowd = [hall.let_in(f"Player {n}") for n in range(4)]
    judge = hall.host.server._wrong

    def slow(guest, packet, started):
        time.sleep(0.02)
        return judge(guest, packet, started)
    monkeypatch.setattr(hall.host.server, "_wrong", slow)
    monkeypatch.setattr(net, "SHARE", 1.0)  # each of them is honest, and it is only the sum that is too much
    most, left = 0.0, []
    for _ in range(40):
        for who, _link in crowd:
            for _ in range(24):  # three packets, one after another: sixty milliseconds at least, and we begin with thirty
                walk(who, 0, 0, 0, False, False, False, False)
        time.sleep(0.01)
        hall.host.step(0)
        most = max(most, hall.host._hears)
        left.append(len(hall.host._claims))
    assert most > 1.5 * net.HEARS and any(left) and 0 in left[-20:]  # at first something stays behind, and then we catch up
    monkeypatch.undo()
    for _ in range(60):
        hall.host.step(0)
    assert hall.host._hears == net.HEARS and not hall.host._claims
    hall.close()
