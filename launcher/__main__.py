"""Keeps a server running, and the versions it can run.

    python installer/build.py --folder             make one, from these files

    python -m launcher setup build/lore-0.4.0      a home for it, with a launcher and a Python of its own, and this version as the first

After that its commands are those of lore-server in that home. Without any word it shows a menu.

    lore-server start                       begin the server, and stay with it: if it breaks it is begun again
    lore-server stop, restart, status, log
    lore-server order say Back in a minute  anything one can type into a server's window
    lore-server settings players 64         change server.properties. Without words: what stands in it

    lore-server add build/lore-0.4.0        keep a version. With --as NAME under another name
    lore-server versions                    which there are, and what each would do with the world as it is now
    lore-server try 0.4.0                   run it on a copy of the world, for this computer only
    lore-server use 0.4.0                   go to that one. If it does not come up, the old one runs again and the world is as it was
    lore-server back                        to the one before
    lore-server stay                        call it off, while people are still being warned
    lore-server forget 0.3.3                delete one. The world stays

    lore-server backup, backups             copy the world now, and which copies there are
    lore-server restore NAME                the world goes back to that copy. How it is now is copied too

    lore-server bring D:/lore/world_saves   take over the world, the key and the settings of a server that ran without a launcher

    lore-server setup FOLDER                put the launcher of that version in the place of this one, after: leave
    lore-server remove                      it does not begin with the computer any more. Its home stays

All of it is in one folder: --home, or else {home}
"""

import argparse
import io
import os
import sys
from pathlib import Path

from .doing import WARN, back_up, before, bring, copies, go_to, log, needs_old, restart, restore, say, settings, start, status, stop, table, try_out
from .installed import remove, set_up
from .keeper import ask, keep, kept
from .panel import panel
from .versions import WINDOWS, Home, No


def usual() -> Path:
    if WINDOWS:
        return Path(os.environ["LOCALAPPDATA"]) / "Programs" / "lore-server"
    return Path.home() / ".local/share/lore-server"


def main() -> None:
    for out in (sys.stdout, sys.stderr):  # a console may know fewer letters than people have in their names
        if isinstance(out, io.TextIOWrapper):
            out.reconfigure(errors="replace")
    asked = argparse.ArgumentParser(prog="lore-server", description=(__doc__ or "").replace("{home}", str(usual())), formatter_class=argparse.RawDescriptionHelpFormatter)
    asked.add_argument("--home", type=Path, default=usual(), metavar="FOLDER", help="where the versions and the world are")
    does = asked.add_subparsers(dest="does")
    for name in ("start", "stop", "restart", "status", "log", "versions", "stay", "backup", "backups", "remove", "leave"):
        does.add_parser(name)
    add, setup, keeps, use, back = (does.add_parser(name) for name in ("add", "setup", "keep", "use", "back"))
    for each in (add, setup):
        each.add_argument("folder", type=Path)
    add.add_argument("--as", dest="name", default="", metavar="NAME")
    setup.add_argument("--called", default="", metavar="NAME", help="for a fork, so that it can stand beside lore")
    keeps.add_argument("--still", action="store_true")
    old = does.add_parser("bring")
    old.add_argument("folder", type=Path)
    old.add_argument("--while-it-runs", action="store_true", help="only to rehearse")
    again = does.add_parser("restore")
    for each in (use, again, does.add_parser("try"), does.add_parser("forget")):
        each.add_argument("name")
    for each in (use, back, again):
        each.add_argument("--in", dest="seconds", type=int, default=WARN, metavar="SECONDS", help="how long people are warned, if somebody plays")
    for each in (use, back):
        each.add_argument("--old-world", action="store_true", help="with the world as it was when that version was left")
    does.add_parser("order").add_argument("words", nargs="+")
    does.add_parser("settings").add_argument("words", nargs="*")
    options = asked.parse_args()
    home = Home(options.home.resolve())
    fine = True
    try:
        match options.does:
            case None:
                panel(home)
            case "setup":
                print(set_up(home, options.folder, options.called, kept(home)))
            case "remove":
                print(remove(home))
            case "add":
                made = home.add(options.folder, options.name)
                print(f"{made.name} is in {made.folder}. With the world as it is now: {home.meets(made)}")
            case "versions":
                print(table(home))
            case "forget":
                home.forget(options.name)
                print(f"{options.name} is gone. The world is as it was")
            case "try":
                fine = try_out(home, options.name) == 0
            case "use" | "back":
                version = home.named(options.name) if options.does == "use" else before(home)
                if not options.old_world and (why := needs_old(home, version)):
                    raise No(f"{why}. If that is what you want, say it once more with --old-world")
                fine = go_to(home, version.name, options.seconds, "old" if options.old_world else "")
            case "stay" | "leave":
                print(ask(home, options.does))
            case "bring":
                print(bring(home, options.folder, options.while_it_runs))
            case "backup":
                print(back_up(home))
            case "backups":
                print(copies(home))
            case "restore":
                fine = restore(home, options.name, options.seconds)
            case "start":
                fine = start(home)
            case "stop":
                stop(home)
            case "restart":
                restart(home)
            case "status":
                print(status(home))
            case "log":
                print(log(home))
            case "order":
                say(home, " ".join(options.words))
            case "settings":
                print(settings(home, *options.words) or "It counts from the next start")
            case "keep":
                if not keep(home, still=options.still):
                    print("There is a keeper already")
            case _:
                asked.error("That is no command")
    except (No, OSError) as why:
        sys.exit(str(why))
    except KeyboardInterrupt:
        sys.exit("It goes on without this window. status says how far it is")
    if not fine:
        sys.exit(1)


if __name__ == "__main__":
    main()
