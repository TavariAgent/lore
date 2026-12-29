"""What one sees when one opens it: a menu of text, for this computer and for a rented one without a screen. It only asks. Closing it stops nothing."""

from .doing import (WARN, back_up, before, clear_screen, copies, go_to, log, needs_old, restart, restore, say, settings, start, status, stop, table, try_out)
from .installed import NAME, called
from .keeper import ask, kept
from .versions import Home, No, load

MENU = """
  1  {turn}
  2  Restart
  3  Versions
  4  Say something to everyone
  5  Settings
  6  Log
  7  Copies of the world
  8  Another order, like who, kick or ban
  0  Close this. The server goes on
"""


def sure(question: str) -> bool:
    return input(f"{question} (yes or no) ").strip().lower() in ("y", "yes")


def runs(home: Home) -> bool:
    return kept(home) and load(home.root / "state.json").get("state") in ("starting", "running", "waiting")


def to(home: Home, name: str) -> None:
    version = home.named(name)
    old = needs_old(home, version)
    if old:
        print(old)
    if sure(f"Go to {version.name}?" if not old else f"Go back to {version.name} and that world?"):
        go_to(home, version.name, WARN, "old" if old else "")


def versions(home: Home) -> None:
    print(table(home))
    words = input("\n  use NAME, back, try NAME, forget NAME, stay, or nothing: ").split()
    match words:
        case ["use", name]:
            to(home, name)
        case ["back"]:
            to(home, before(home).name)
        case ["try", name]:
            try_out(home, name)
        case ["stay"]:
            print(ask(home, "stay"))
        case ["forget", name]:
            if sure(f"Delete {home.named(name).name}? The world stays"):
                home.forget(name)
                print(f"{name} is gone")
        case []:
            pass
        case _:
            print("Nobody knows what that is")


def worlds(home: Home) -> None:
    print(copies(home))
    match input("\n  new, back NAME, or nothing: ").split():
        case ["new"]:
            print(back_up(home))
        case ["back", name]:
            if sure("The world goes back to how it was then, and people lose what they did since. How it is now is kept as a copy. Do it?"):
                restore(home, name)
        case []:
            pass
        case _:
            print("Nobody knows what that is")


def chosen(home: Home, what: str) -> None:
    match what:
        case "1":
            if not runs(home):
                start(home)
            elif sure("Stop it for everyone who plays?"):
                stop(home)
        case "2":
            if sure("End it and begin it again?"):
                restart(home)
        case "3":
            versions(home)
        case "4":
            if words := input("  What? ").strip():
                say(home, f"say {words}")
        case "5":
            print(settings(home))
            if line := input("\n  A name and what it is to be, like players 64, or nothing: ").split():
                settings(home, *line)
                print("It counts from the next start. For players, password, per-address and about, the order reload is enough")
        case "6":
            print(log(home))
        case "7":
            worlds(home)
        case "8":
            if words := input("  Which? ").strip():
                say(home, words)
        case _:
            print("Nobody knows what that is")


def panel(home: Home) -> None:
    while True:
        clear_screen()
        print(f"{(called(home) or NAME).replace('-', ' ')}\n\n    {status(home)}\n{MENU.format(turn='Stop' if runs(home) else 'Start')}")
        try:
            what = input("  ").strip()
            if what == "0":
                return
            if not what:
                continue  # it only looks again
            print()
            chosen(home, what)
        except (No, OSError) as why:
            print(why)
        except KeyboardInterrupt:
            print()
            continue
        except EOFError:
            return
        try:
            input("\n  Enter goes on ")
        except (KeyboardInterrupt, EOFError):
            return
