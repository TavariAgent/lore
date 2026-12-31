"""Two sides on real sockets, and strangers who mean no good."""

import random
import socket
import threading
import time
from dataclasses import replace

import pytest

from world_base.host import open_host
from world_base.world import wire
from world_base.world.actions import dig, walk
from world_base.world.body import TICKS
from world_base.world.cells import Removal
from world_base.world.confirm import Facing, News, Packet, Passer, Say, Sight, Style, Verdict
from world_base.world.ground import Ground
from world_base.world.life import Life
from world_base.world.net import FROM_PLAYERS, PLAYERS_SAY, VERSION, Hello, NoEntry, Pipe, fair_name, own_key, split, visit
from world_base.world.wire import Garbled, pack, unpack

LAND = Ground(2026)


@pytest.fixture
def host():
    made = open_host(bind="127.0.0.1", port=0, password="", admins=("Joe",), most=3, keep=False, homes=False)
    made.log = lambda _: None
    made.server._ground.commons = ()  # so that these may dig where they arrive
    stop = threading.Event()

    def run():
        while not stop.is_set():
            made.step()

    # The save belongs to the thread that opened it, so ask sqlite not to mind: only one of us is ever at it.
    import sqlite3
    old = made._store._db
    made._store._db = sqlite3.connect(":memory:", check_same_thread=False)
    old.backup(made._store._db)
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    yield made
    stop.set()
    thread.join()
    made.close()


def join(host, name, secret=None, password=""):
    return visit(f"127.0.0.1:{host.port}", name, secret or name.encode().ljust(32), LAND.twin(), password)


def live(*pairs, seconds=1.0, each=None):
    """Play at real speed."""
    began, done = time.perf_counter(), 0
    while (now := time.perf_counter() - began) < seconds:
        while done < now * TICKS:
            for me, _ in pairs:
                (each or (lambda who: walk(who, 0, 0, 0, False, False, False, False)))(me)
            done += 1
        for _, link in pairs:
            link.listen()
        time.sleep(0.002)


def until(true, *pairs, seconds=5.0):
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        if true():
            return True
        live(*pairs, seconds=0.05)
    return False


def test_what_several_are_told_is_packed_once_and_reads_the_same():
    """The bytes are what they always were, so no game that is out there can tell."""
    here, there = (Passer(n, 10**9, -5, 7, 65535, 3, 9, 512, 256, worn=(1, 2), stroke=(5, -6)) for n in (1, 2))
    hole = News(7, Removal(1, 2, 3, 4))
    told = [Sight(9, (), people=(here, there), flames=((1, 2, 3, 4, 5, 6),)), Sight(9, (), people=(there,)), hole, News(8, hole.what), Sight(10, ()), Verdict(True, 1, (1,))]
    known = {}
    assert [pack(what, known) for what in told] == [pack(what) for what in told] and [unpack(pack(what, known)) for what in told] == told
    assert {id(what) for what in (here, there, hole.what)} == known.keys()  # each of them once


def test_whatever_is_said_arrives_as_it_was():
    for what in (0, -33, 200, 1 << 70, -(1 << 63), 1.5, "héllo", None, True, (1, (2, "x"), [3]), Facing(5, -6), Life(bag=(1, 2)),
                 Packet(1, 2, 3, (("walk", (1, True, -5)),), (1 << 64) - 1)):
        assert unpack(pack(what)) == what


def test_no_bytes_can_do_harm():
    dice = random.Random(4)
    good = pack(Packet(1, 2, 3, (("walk", (1, 0, -5)),) * 8, 99))
    for _ in range(20_000):
        data = bytearray(good if dice.random() < 0.6 else dice.randbytes(dice.randrange(60)))
        for _ in range(dice.randrange(5)):
            if data:
                data[dice.randrange(len(data))] = dice.randrange(256)
        try:
            unpack(bytes(data), PLAYERS_SAY)
        except Garbled:
            pass


def test_a_player_cannot_speak_for_the_server():
    with pytest.raises(Garbled):
        unpack(pack(Verdict(True, 1, (1,))), PLAYERS_SAY)
    with pytest.raises(TypeError):
        pack(object())
    assert not wire.travels(object)


def test_two_people_meet_talk_and_dig(host):
    (a, la), (b, lb) = join(host, "Anna"), join(host, "Bob")
    assert until(lambda: la.known and lb.known, (a, la), (b, lb))
    assert {each.name for each in la.known.values()} == {"Bob"}
    lb.tell(Say("hello \x1b[31mthere"))
    lb.tell(Style("Monk of Moss", "leaf", (0x336699,)))
    lb.tell(Facing(16384, 0))
    assert until(lambda: la.said and la.known[lb.number].title, (a, la), (b, lb))
    assert (la.said[-1].name, la.said[-1].text) == ("Bob", "hello [31mthere") and la.known[lb.number].icon == "leaf"
    assert until(lambda: any(each.number == lb.number and each.heading == 16384 for each in la._who.crowds.get(la.beat, ())), (a, la), (b, lb))
    heard = la._seen
    assert until(lambda: dig(b, 0, 19661, -62517), (a, la), (b, lb))
    assert until(lambda: la._seen > heard, (a, la), (b, lb))
    assert until(lambda: la.confirmed > 0, (a, la), (b, lb))
    assert la.refused == lb.refused == 0, [guest.flags for guest in host.server.guests.values()]


def test_someone_who_leaves_comes_back_where_they_were(host):
    a, la = join(host, "Anna")
    b, lb = join(host, "Bob")
    live((a, la), (b, lb), seconds=1.0, each=lambda who: walk(who, 0, 1024, 0, False, False, False, False))
    assert until(lambda: not la._sent, (a, la), (b, lb))
    stood = a.body.y
    la._post.pipe.close()
    assert until(lambda: all(each.asleep for each in lb.known.values()), (b, lb))
    again, _ = join(host, "anna", secret=b"Anna".ljust(32))  # however it is written
    assert abs(again.body.y - stood) < 2000


def test_a_name_belongs_to_whoever_had_it_first(host):
    _, la = join(host, "Anna")
    with pytest.raises(NoEntry, match="already playing"):
        join(host, "Anna")
    la._post.pipe.close()
    time.sleep(0.1)
    with pytest.raises(NoEntry, match="belongs to someone else"):
        join(host, "Anna", secret=b"a thief".ljust(32))


def test_only_the_named_are_admins(host):
    assert join(host, "Joe")[0].admin and not join(host, "Anna")[0].admin


def test_a_password_a_full_house_and_a_ban(host):
    host._password = "moss"
    for wrong in ("", "Moss"):
        with pytest.raises(NoEntry, match="password"):
            join(host, "Anna", password=wrong)
    links = [join(host, name, password="moss")[1] for name in ("Anna", "Bob", "Cleo")]
    with pytest.raises(NoEntry, match="full"):
        join(host, "Dan", password="moss")
    host._password = ""
    assert links


@pytest.mark.parametrize("rubbish", [b"GETS / HTTP/1.1\r\n\r\n", b"\xff" * 64, b"\x00\x00\x00\x02\x01\x00\x00", (FROM_PLAYERS + 18).to_bytes(4, "big") + b"\0"])
def test_strangers_are_shown_the_door(host, rubbish):
    a, la = join(host, "Anna")
    with socket.create_connection(("127.0.0.1", host.port)) as stranger:
        stranger.sendall(rubbish)
        stranger.settimeout(3)
        assert stranger.recv(10) == b""
    live((a, la), seconds=0.2)
    assert la.refused == 0


def test_nobody_acts_as_someone_else_or_from_another_version(host):
    _, la = join(host, "Anna")
    b, lb = join(host, "Bob")
    lb._post.send(Packet(la.number, 1, 0, (("walk", (0,) * 7),), 5))
    with pytest.raises(NoEntry, match="gone"):
        live((b, lb), seconds=2)
    pipe = Pipe(socket.create_connection(("127.0.0.1", host.port)), 1 << 20)
    pipe.send(Hello(VERSION + "!", "Eve"))
    pipe.flush()
    time.sleep(0.2)
    assert "This server runs" in pipe.read()[0].why


def test_what_somebody_did_before_they_were_cut_off_still_counts(host):
    a, la = join(host, "Anna")
    assert until(lambda: la.confirmed > 0, (a, la))
    dug, sent, pipe = len(host.server.news), [], la._post.pipe
    la._post = type("Tap", (), {"send": lambda _, packet: sent.append(packet), "collect": lambda _: ()})()
    assert until(lambda: dig(a, 0, 19661, -62517), (a, la))
    live((a, la), seconds=0.2)
    for packet in sent:
        pipe.send(packet)
    pipe.send(replace(sent[-1], who=99))  # all in one go, so it is heard in one step
    pipe.flush()
    assert until(lambda: not host.server.guests)
    assert len(host.server.news) == dug + 1


def test_a_flood_waits_and_nobody_else_does(host):
    """After the server has stood still for a while, everybody has a lot to say at once. That is no reason to throw anybody out."""
    (a, la), (b, lb) = join(host, "Anna"), join(host, "Bob")
    for n in range(600):
        la.tell(Facing(n, 1))
    la.tell(Say("done"))
    la._post.pipe.flush()
    was = lb.confirmed
    live((b, lb), seconds=1.0)
    assert lb.confirmed - was > 5 and not any(said.text == "done" for said in lb.said)
    assert until(lambda: any(said.text == "done" for said in lb.said), (a, la), (b, lb), seconds=8)  # all of it was heard in the end
    assert len(host.server.guests) == 2


def test_names_places_and_keys(tmp_path):
    assert fair_name("Joe O'Neil") and not any(map(fair_name, ("", "x", " joe", "a\nb", "<b>", "y" * 21, 5)))
    assert split("100.64.0.7") == ("100.64.0.7", 4477) and split("a.b:99") == ("a.b", 99) and split("[::1]")[0] == "::1"
    assert own_key(tmp_path) == own_key(tmp_path) and len(own_key(tmp_path)) == 32


def test_a_host_by_itself_knows_every_rule():
    """In a process of its own, as it runs for real: here, other tests have read the rules already."""
    import subprocess
    import sys
    code = "from world_base import host; from world_base.world.confirm import RULES; print(*RULES)"
    known = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.split()
    assert {"walk", "dig", "swing", "order", "counter"} <= set(known)


def test_what_one_builds_and_pours_the_other_sees(host):
    from world_base.world import admin
    from world_base.world.crafts import bring, outline, pour
    from world_base.world.blade import LOOK
    from world_base.world.things import PLANK
    from world_base.world.works import BY_NAME, settled
    joe, ann = join(host, "Joe"), join(host, "Ann")
    me = joe[0]
    assert admin.order(me, admin.THING, PLANK, 20, 0) and admin.order(me, admin.UNLOCK, 0, 0, 0)
    assert admin.order(me, admin.LEVEL, admin.LEARNED.index("wisdom"), 9, 0) and admin.order(me, admin.FILL, 0, 0, 0)
    live(joe, ann, seconds=0.5)
    spot = settled(me.body.x + 2048, me.body.y, me.body.z)
    assert outline(me, BY_NAME["wall"], *spot, 0)
    live(joe, ann, seconds=0.5)
    number = next(iter(me.ground.works.all))
    assert bring(me, number)
    from world_base.world.actions import wield
    live(joe, ann, seconds=0.5)
    assert wield(me, 6)
    live(joe, ann, seconds=0.5)
    assert pour(me, 0, LOOK * 6 // 10, -LOOK * 8 // 10)
    live(joe, ann, seconds=1.0)
    assert ann[0].ground.works.all == me.ground.works.all and ann[0].ground.works.all[number].stands
    assert ann[1].wet and joe[1].wet and joe[1].refused == ann[1].refused == 0
