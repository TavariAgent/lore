"""A server that anyone may come to: the locked line, the lists, the way out through PIA, and people who mean harm."""

import contextlib
import random
import socket
import sqlite3
import threading
import time
import zlib
from dataclasses import replace

import pytest

from world_base.host import OURS, Outside, open_host
from world_base.world import confirm, lists, net, sleepers
from world_base.world.actions import dig, walk
from world_base.world.body import Body
from world_base.world.cells import Removal
from world_base.world.confirm import Server
from world_base.world.crafts import outline
from world_base.world.ground import COMMONS, Ground
from world_base.world.lists import LISTED, LOOKING, REFUSED, UNREACHED, Ask, Directory, Heard, Here, Listing, Row, Teller, clean, look, talk
from world_base.world.net import VERSION, Hello, NoEntry, Pipe, Proof, Refused, Riddle, fair_name, visit
from world_base.world.pia import Way, way
from world_base.world.safe import Ours, Theirs, Unsafe, proof
from world_base.world.store import Store
from world_base.world.wire import Garbled, pack, unpack

LAND = Ground(2026)


def running(**options):
    """A host in a thread, as in test_net."""
    made = open_host(bind="127.0.0.1", port=0, **{"password": "", "admins": ("Joe",), "most": 4, "keep": False, "homes": False, **options})
    made.said = []
    made.log = made.said.append
    old = made._store._db
    made._store._db = sqlite3.connect(":memory:", check_same_thread=False)
    old.backup(made._store._db)
    stop = threading.Event()

    def run():
        while not stop.is_set():
            made.step()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()

    def end():
        stop.set()
        thread.join()
        made.close()

    return made, end


@pytest.fixture
def two():
    (one, end), (other, finish) = running(), running(survival=True)
    one.about, other.about = replace(one.about, name="The list"), replace(other.about, name="A far one", about="Bring\x1b[31m soup")
    yield one, other
    end()
    finish()


@pytest.fixture
def host():
    made, end = running()
    yield made
    end()


def until(true, seconds=5.0):
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        if true():
            return True
        time.sleep(0.01)
    return False


def come(host, name="Anna", **more):
    return visit(f"127.0.0.1:{host.port}", name, name.encode().ljust(32), LAND.twin(), **more)


# ---- the locked line


def shaken():
    server, player = Ours(b"s" * 32), Theirs()
    fresh, share = server.fresh()
    return server.line(fresh, player.public, b"said"), player.line(server.public, share, b"said")


def test_both_ends_hear_each_other_and_nobody_else_does():
    server, player = shaken()
    assert server.binding == player.binding
    for word in (b"one", b"two", b"two"):
        sealed = player.up.shut(word)
        assert word not in sealed and server.up.open(sealed) == word
    assert player.down.open(server.down.shut(b"back")) == b"back"
    stranger, _ = shaken()
    assert stranger.up.open(player.up.shut(b"one")) is None


def test_nothing_can_be_changed_repeated_or_left_out():
    server, player = shaken()
    first, second = player.up.shut(b"first"), player.up.shut(b"second")
    assert server.up.open(first) == b"first"
    assert server.up.open(first) is None  # said twice, and by now they are out of step for good
    server, player = shaken()
    player.up.shut(b"first")
    assert server.up.open(player.up.shut(b"second")) is None
    server, player = shaken()
    sealed = bytearray(player.up.shut(b"first"))
    sealed[2] ^= 1
    assert server.up.open(bytes(sealed)) is None
    assert second


@pytest.mark.parametrize("key", [b"", b"x", bytes(32), "text", None])
def test_a_key_that_is_none_is_seen(key):
    with pytest.raises(Unsafe):
        Theirs().line(Ours(b"s" * 32).public, key, b"")


def test_what_goes_over_the_line_cannot_be_read(host):
    """Somebody who sits in the middle and passes everything on sees no word of it."""
    door = socket.create_server(("127.0.0.1", 0))
    seen = bytearray()

    def pass_on(one, other):
        with contextlib.suppress(OSError):  # until one of them goes
            while data := one.recv(65536):
                seen.extend(data)
                other.sendall(data)

    def middle():
        one, _ = door.accept()
        other = socket.create_connection(("127.0.0.1", host.port))
        for pair in ((one, other), (other, one)):
            threading.Thread(target=pass_on, args=pair, daemon=True).start()

    threading.Thread(target=middle, daemon=True).start()
    me, link = visit(f"127.0.0.1:{door.getsockname()[1]}", "Anna", b"a" * 32, LAND.twin())
    link.tell(net.Say("a secret word"))
    until(lambda: (link.listen(), link.said)[1])
    assert link.said[-1].text == "a secret word"
    assert b"secret" not in seen and b"Welcome" not in seen


def test_an_impostor_learns_nothing(host):
    """A server that shows the key of another gets nowhere: it does not have the other half."""
    door = socket.create_server(("127.0.0.1", 0))
    got = []

    def lie():
        wire, _ = door.accept()
        pipe = Pipe(wire, 1 << 20)
        hello = []
        until(lambda: hello.extend(pipe.read()) or hello)
        mine = Ours(b"i" * 32)
        _, share = mine.fresh()
        pipe.send(Riddle(host._ours.public, "nonce", True, True, share))
        until(lambda: pipe.flush() or not pipe.out)
        time.sleep(0.3)
        try:
            got.extend(pipe.read())
        except Garbled:
            got.append("noise")
        pipe.close()

    threading.Thread(target=lie, daemon=True).start()
    with pytest.raises(NoEntry):
        visit(f"127.0.0.1:{door.getsockname()[1]}", "Anna", b"a" * 32, LAND.twin(), password="moss")
    assert until(lambda: got) and got == ["noise"]


def test_the_server_has_to_be_the_one_on_the_list(host):
    row = look("127.0.0.1", host.port)[0][0]
    _, link = come(host, expected=row.key)
    link._post.pipe.close()
    with pytest.raises(NoEntry, match="not the server"):
        come(host, "Bob", expected="00" * 32)


def test_a_proof_is_worth_nothing_on_another_line(host):
    """What was proved on one connection cannot be used on the next."""
    _, link = come(host)
    link._post.pipe.close()
    until(lambda: not host.server.guests)
    pipe, mine = Pipe(socket.create_connection(("127.0.0.1", host.port)), 1 << 25), Theirs()
    hello = Hello(VERSION, "Anna", mine.public)
    pipe.send(hello)
    said = []
    until(lambda: (pipe.flush(), said.extend(pipe.read(one=True)), said)[2])
    line = mine.line(said[0].server, said[0].share, pack(hello) + pack(said[0]))
    pipe.guard(line, player=True)
    pipe.send(Proof("", proof(b"k" * 32, b"another nonce", b"another line"), "", 0, 0))
    until(lambda: (pipe.flush(), said.extend(pipe.read(one=True)), len(said) > 1)[2])
    assert isinstance(said[1], Refused) and "belongs to someone else" in said[1].why


def test_an_older_game_is_told_so(host):
    said = []
    pipe = Pipe(socket.create_connection(("127.0.0.1", host.port)), 1 << 20)
    pipe.send(Hello("lore 99", "Anna"))
    until(lambda: (pipe.flush(), said.extend(pipe.read(one=True)), said)[2])
    assert isinstance(said[0], Refused) and VERSION in said[0].why


# ---- lists


def test_a_server_gets_on_a_list_and_off_it(two):
    keeper, far = two
    keeper.list = Directory(anywhere=True)
    assert [row.name for row in look("127.0.0.1", keeper.port)[0]] == ["The list"]
    heard, _ = talk("127.0.0.1", keeper.port, Here(far.port), Heard)
    assert heard.state == LOOKING
    assert until(lambda: len(look("127.0.0.1", keeper.port)[0]) == 2)
    rows, took = look("127.0.0.1", keeper.port)
    assert (rows[1].name, rows[1].about, rows[1].address, rows[1].port, rows[1].survival) == ("A far one", "Bring[31m soup", "127.0.0.1", far.port, True)
    assert rows[0].lists and not rows[1].lists and took < 1 and rows[1].key == far._ours.public.hex()
    assert talk("127.0.0.1", keeper.port, Here(far.port), Heard)[0].state == LISTED
    _, link = visit(f"{rows[1].address}:{rows[1].port}", "Anna", b"a" * 32, LAND.twin(), expected=rows[1].key)  # and that is all it takes to be there
    assert until(lambda: look("127.0.0.1", far.port)[0][0].players == 1)
    link._post.pipe.close()
    keeper.shun("127.0.0.1", True)
    assert until(lambda: len(look("127.0.0.1", keeper.port)[0]) == 1)
    assert talk("127.0.0.1", keeper.port, Here(far.port), Heard)[0].state == REFUSED


def test_what_cannot_be_reached_is_not_listed(two):
    keeper, _ = two
    keeper.list = Directory(anywhere=True)
    with socket.create_server(("127.0.0.1", 0)) as gone:
        port = gone.getsockname()[1]
    talk("127.0.0.1", keeper.port, Here(port), Heard)
    assert until(lambda: talk("127.0.0.1", keeper.port, Here(port), Heard)[0].state == UNREACHED)
    assert len(look("127.0.0.1", keeper.port)[0]) == 1


def test_no_list_no_home_addresses_and_no_nonsense(host):
    assert talk("127.0.0.1", host.port, Here(4477), Heard)[0].state == REFUSED
    book = Directory()
    for place in ("127.0.0.1", "192.168.1.4", "10.8.0.1", "nonsense"):
        assert book.hear(4477, place).state == REFUSED
    for port in (0, -1, 70000, "4477", True, None):
        assert book.hear(port, "9.9.9.9").state == REFUSED


def test_a_list_has_an_end():
    book = Directory(finder=lambda address, port: ([Row("x", "", address, port, "", "", 0, 1, True, True, False, True)], 0.0))
    assert [book.hear(port, "9.9.9.9").state for port in range(1, 11)].count(REFUSED) == 2
    for number in range(400):
        book.hear(4477, f"8.8.{number // 200}.{number % 200 + 1}")
    assert len(book._known) == lists.MOST
    assert until(lambda: (book.step(), len(book.rows()) == lists.MOST)[1])
    assert book.hear(4477, "1.1.1.1").state == REFUSED
    next(iter(book._known.values())).state = UNREACHED  # but whoever cannot be reached makes room
    assert book.hear(4477, "1.1.1.1").state == LOOKING
    for each in book._known.values():
        each.heard -= lists.STALE + 1
    book.step()
    assert not book.rows()
    book.close()


@pytest.mark.parametrize("bad", [None, (), Row("x", "", "a", 0, "", "", 0, 0, True, True, True, True), Row("x", "", "http://a/", 5, "", "", 0, 0, True, True, True, True),
                                 Row("x", "", "a", 5, "", "", -1, 0, True, True, True, True), Row("x", "", "a", "5", "", "", 0, 0, True, True, True, True)])
def test_a_row_that_cannot_be_shown_is_left_out(bad):
    assert clean(bad) is None


def test_a_list_out_there_does_not_send_us_round_our_own_home(monkeypatch):
    row = Row("x", "", "", 4477, "", "", 0, 1, True, True, False, True)
    monkeypatch.setattr(lists, "talk", lambda *_: (Listing((row, replace(row, address="192.168.1.1"), replace(row, address="9.9.9.8"))), 0.1))
    assert [each.address for each in look("9.9.9.9", 1)[0]] == ["9.9.9.9", "9.9.9.8"]
    assert len(look("192.168.1.7", 1)[0]) == 3


def test_where_the_lists_are(tmp_path):
    ours, mine = tmp_path / "ours.txt", tmp_path / "mine.txt"
    ours.write_text("# words\nhttps://a.example/list.txt\n5.5.5.5:99\nnonsense:port\n")
    assert lists.add("6.6.6.6", mine) and not lists.add("6.6.6.6", mine)
    said = {"https://a.example/list.txt": "7.7.7.7:1234 # moved\nhttps://b.example/\n5.5.5.5:99"}
    assert lists.known((ours, mine), said.__getitem__) == [("7.7.7.7", 1234), ("5.5.5.5", 99), ("6.6.6.6", net.PORT)]

    def dead(url):
        raise OSError("no network")

    assert lists.known((ours, mine), dead) == [("5.5.5.5", 99), ("6.6.6.6", net.PORT)]
    with pytest.raises(ValueError):
        lists.add("5.5.5.5:abc", mine)


# ---- out through PIA


def test_pia_is_asked_and_understood():
    says = {"connectionstate": "Connected", "portforward": "41234", "vpnip": "9.9.9.9"}
    assert way(says.get) == Way("9.9.9.9", 41234)
    for what, answer in (("connectionstate", ""), ("connectionstate", "Reconnecting"), ("portforward", "Inactive"), ("portforward", "Attempting"),
                         ("portforward", "Unavailable"), ("vpnip", "Unknown")):
        got = way({**says, what: answer}.get)
        assert not got.port and not got.address and got.why


def test_the_door_follows_pia(tmp_path):
    ports = []
    for _ in range(2):
        with socket.create_server(("127.0.0.1", 0)) as free:
            ports.append(free.getsockname()[1])
    host = open_host(bind="127.0.0.1", port=0, password="", admins=(), most=2, keep=False, homes=False)
    host.log = lambda _: None
    post = tmp_path / "servers.txt"
    post.write_text("# mine\n1.2.3.4:5  # a friend\n")
    teller = Teller(0, lists=lambda: [])
    outside = Outside(host, teller, post, behind=True)

    def open_at(port):
        try:
            socket.create_connection(("127.0.0.1", port), 1).close()
        except OSError:
            return False
        return True

    outside.found.put(Way("", 0, "not yet"))
    outside.step()
    assert teller.port == 0 and open_at(host.port) and not open_at(ports[0])
    for number, port in enumerate(ports):
        outside.found.put(Way(f"9.9.9.{number}", port))
        outside.step()
        assert open_at(port) and open_at(host.port) and (teller.port, teller.itself) == (port, (f"9.9.9.{number}", port))
        assert post.read_text() == f"# mine\n1.2.3.4:5  # a friend\n9.9.9.{number}:{port}  {OURS}\n"
    assert not open_at(ports[0])
    assert lists.lines(post.read_text())[-1] == f"9.9.9.1:{ports[1]}"
    outside.found.put(Way("", 0, "PIA is not connected"))  # and nobody is told where we are now, since that would be home
    outside.step()
    assert teller.port == 0 and not open_at(ports[1]) and open_at(host.port)
    host.close()


def test_nothing_is_told_when_it_would_show_our_home(two):
    keeper, far = two
    keeper.list, said = Directory(anywhere=True), []
    where = "127.0.0.1", keeper.port
    away = Teller(far.port, lambda: [where], said.append, 0.05, sure=lambda: False).start()
    time.sleep(0.3)
    assert not keeper.list._known
    away.stop()
    seen = Teller(far.port, lambda: [where], said.append, 0.05, itself=("9.9.9.9", far.port)).start()
    assert until(lambda: any("split tunnel" in each for each in said))
    assert seen._over


def test_a_teller_says_when_it_is_listed(two):
    keeper, far = two
    keeper.list, said = Directory(anywhere=True), []
    teller = Teller(far.port, lambda: [("127.0.0.1", keeper.port)], said.append, 0.05).start()
    assert until(lambda: any("On the list" in each for each in said))
    teller.stop()
    assert len(said) == 1


# ---- strangers


def test_names_that_only_look_like_others():
    assert all(map(fair_name, ("Joe", "Zoë", "Иван", "太郎", "O'Neill", "Moss 2")))
    assert not any(map(fair_name, ("Jое", "Ｊoe", "Joe\u200b", "J\u0300oe", "x" * 21)))  # the first has Cyrillic letters in it


def test_an_admins_name_can_only_be_begun_at_home(host, monkeypatch):
    monkeypatch.setattr(net, "_HOME", ())
    with pytest.raises(NoEntry, match="kept for whoever runs"):
        come(host, "Joe")
    monkeypatch.undo()
    _, link = come(host, "Joe")
    link._post.pipe.close()
    until(lambda: not host.server.guests)
    monkeypatch.setattr(net, "_HOME", ())
    me, link = come(host, "Joe")  # and from then on from anywhere
    assert me.admin


def test_one_address_can_only_do_so_much(host, monkeypatch):
    monkeypatch.setattr(net, "_HOME", ())
    monkeypatch.setattr(net, "NEW_NAMES", 2)
    for name in ("Anna", "Bob"):
        come(host, name)[1]._post.pipe.close()
        until(lambda: not host.visitors)
    with pytest.raises(NoEntry, match="new names"):
        come(host, "Cleo")
    come(host, "Anna")[1]._post.pipe.close()  # she was here before
    until(lambda: not host.visitors)
    held = [socket.create_connection(("127.0.0.1", host.port)) for _ in range(net.PER_PLACE + 3)]
    assert until(lambda: sum(each.place == "127.0.0.1" for each in host.visitors) == net.PER_PLACE)
    assert until(lambda: any("--per-address 0" in each for each in host.said))
    for each in held:
        each.close()
    until(lambda: not host.visitors)
    host.per_place = 0
    come(host, "Cleo")[1]._post.pipe.close()


def test_a_crowd_in_the_door_does_not_keep_anyone_out(host):
    held = [socket.create_connection(("127.0.0.1", host.port)) for _ in range(120)]
    _, link = come(host)
    link._post.pipe.close()
    assert len(host.visitors) <= net.WAITING + 1
    for each in held:
        each.close()


def test_noise_does_no_harm(host):
    dice = random.Random(7)
    good = net._frame(net._body(Hello(VERSION, "Bob", Theirs().public)))
    me, link = come(host)
    for turn in range(150):
        bad = bytearray(good + dice.randbytes(dice.randrange(80)))
        for _ in range(dice.randrange(1, 5)):
            bad[dice.randrange(len(bad))] = dice.randrange(256)
        with socket.create_connection(("127.0.0.1", host.port)) as wire:
            wire.sendall(bytes(bad) if turn % 3 else dice.randbytes(dice.randrange(200)))
    for _ in range(10):
        walk(me, 0, 0, 0, False, False, False, False)
        link.listen()
        time.sleep(0.01)
    assert not link._post.pipe.shut and not any("broke something" in each or "Error" in each for each in host.said), host.said


def test_a_ban_and_its_end(host, monkeypatch):
    monkeypatch.setattr(net, "_HOME", ())
    come(host, "Anna")
    assert host.kick("anna", ban=True) and host.banned == {"anna", "127.0.0.1"}
    with pytest.raises(NoEntry):
        come(host, "Bob")
    assert host.unban("127.0.0.1") and not host.unban("somebody")
    with pytest.raises(NoEntry, match="banned"):
        come(host, "Anna")
    host.per_place = 0  # everyone has the same address here
    come(host, "Bob")
    assert host.kick("Bob", ban=True) and host.banned == {"anna", "bob"}


# ---- everyone's ground, and those who went


def test_nobody_walls_in_the_start(host):
    me, link = come(host)
    x, y = host.server._ground.commons[0]
    assert me.ground.commons and me.ground.shared(x, y) and not me.ground.shared(x + COMMONS, y)
    assert until(lambda: (walk(me, 0, 0, 0, False, False, False, False), link.listen(), me.body.grounded)[2])
    assert not dig(me, 0, 19661, -62517)
    assert not outline(me, 0, me.body.x, me.body.y, me.body.z, 0)
    boss, other = come(host, "Joe")
    assert until(lambda: (walk(boss, 0, 0, 0, False, False, False, False), other.listen(), time.sleep(0.01), dig(boss, 0, 19661, -62517))[3])


def test_a_much_dug_world_arrives_whole(monkeypatch):
    host = open_host(bind="127.0.0.1", port=0, password="", admins=(), most=2, keep=False, homes=False)
    host.log = lambda _: None
    holes = [Removal(1 << 34, number << 11, -(number % 900), 1500) for number in range(net.CHUNK * 2 + 77)]
    host.server.news += holes
    told = []
    monkeypatch.setattr(net, "arrive", lambda welcome, ground: (told.append(welcome.holes), confirm.arrive(welcome, ground))[1])
    got = []
    for name in ("Anna", "Bob"):
        thread = threading.Thread(target=lambda name=name: got.append(come(host, name)), daemon=True)
        thread.start()
        until(lambda: host.step() or not thread.is_alive(), 30)
    assert len(host._dug) == 2
    assert len(got) == 2 and told == [tuple(holes)] * 2
    host.close()


def test_holes_survive_the_way():
    holes = [Removal(-5, 1 << 40, -9, 3), Removal(0, 0, 0, 1)]
    body = net.dug(holes)
    data = zlib.decompress(body[1:]) if body[0] else body[1:]
    assert net.undug(unpack(data).rows) == holes
    for bad in (b"x", "text", None):
        with pytest.raises(Garbled):
            net.undug(bad)


def test_who_has_been_away_for_long_is_not_lying_there(tmp_path, monkeypatch):
    now, clock = [0.0], [1_000_000.0]
    monkeypatch.setattr("time.time", lambda: clock[0])

    def world():
        return Server(LAND.twin(), lambda: now[0], Store(2026, tmp_path))

    server = world()
    number = server.join("Anna", Body(0, 0, LAND.height(0, 0), grounded=True)).number
    server.guests[number].person.life.mana = 7
    server.leave(number)
    assert server.asleep.of("Anna") and server._store.gone_since("Anna") == clock[0]
    clock[0] += sleepers.FADES - 60
    server._fade()
    assert server.asleep.all
    server.close()
    server = world()
    assert server.asleep.of("Anna")  # it is not the server's running that counts
    clock[0] += 120
    server._fade()
    assert not server.asleep.all
    server.close()
    server = world()
    assert not server.asleep.all
    back = server.join("Anna", Body(1000, 0, 0))
    assert back.life.mana == 7 and back.body.x == 0
    server.close()


def test_the_key_of_a_server_lasts(tmp_path):
    first = Store(1, tmp_path)
    assert not first.known_as()
    key = first.identity()
    assert first.known_as() and Store(1, tmp_path).identity() == key and len(key) == 32
    first.lock("Anna", b"k" * 32)
    first.forget_keys()  # with another key all names are to be had again: what they were kept with came from it
    assert first.key("Anna") is None
    assert not Store(1, None).known_as() and Store(1, None).identity() != Store(1, None).identity()


def test_two_who_come_over_the_line_each_have_a_home():
    host, end = running(homes=True)
    try:
        (a, first), (b, _) = come(host, "Ada"), come(host, "Bo")
        assert until(lambda: (first.listen(), a.ground.lots.of(b.mark))[1])
        for who in (a, b):
            lot = who.ground.lots.of(who.mark)
            assert who.ground.lots.at(who.body.x, who.body.y) == lot == host.server._ground.lots.of(who.mark) and who.ground.works.all.keys() >= host.server._ground.lots.put_up[lot.key].keys()
    finally:
        end()
