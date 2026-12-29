"""What is remembered is worked out once, however many ask, and only so much of it is kept."""

import threading
import time

import pytest

from world_base.world.kept import Kept


def test_it_is_worked_out_once_however_many_ask():
    made, had = [], []

    def slowly(key):
        made.append(key)
        time.sleep(0.05)
        return [key]
    kept = Kept(slowly, 8)
    threads = [threading.Thread(target=lambda: had.append(kept(4))) for _ in range(8)]
    for each in threads:
        each.start()
    for each in threads:
        each.join()
    assert made == [4] and len(had) == 8 and all(each is had[0] for each in had)


def test_the_one_nobody_asked_for_the_longest_is_forgotten_first():
    kept = Kept(lambda key: -key, 3)
    assert [kept(n) for n in (1, 2, 3)] == [-1, -2, -3]
    assert kept(1) == -1 and kept.lacking([2, 9]) == [9]
    kept.put(4, "from elsewhere")
    assert len(kept) == 3 and kept.lacking([1, 2, 3, 4]) == [3] and kept(4) == "from elsewhere"


def test_when_one_breaks_the_next_who_asks_tries_again():
    tries = []

    def once(key):
        tries.append(key)
        return 1 // (len(tries) - 1)
    kept = Kept(once, 3)
    with pytest.raises(ZeroDivisionError):
        kept(5)
    assert kept(5) == 1 and kept(5) == 1 and tries == [5, 5]


def test_nothing_is_an_answer_too():
    asked = []
    kept = Kept(asked.append, 3)
    assert kept(1) is None and kept(1) is None and asked == [1] and not kept.lacking([1])
