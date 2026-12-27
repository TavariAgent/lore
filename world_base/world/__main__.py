"""python -m world_base.world : stand, fly, and walk, and print what the world did."""

import time
from collections import Counter

from engine_tools.type_sis import timer_tallies

from .planet import AROUND_M, RADIUS_M, home, turned
from .ring import FACE_STEPS, STEPS_PER_M
from .runner import OWNER, SisterRunner
from .segments import STRIDES, horizon_m
from .stream import Streamer, local_server
from .surface import Patch, U64

SEED = 2026


def main() -> None:
    print(f"a planet {AROUND_M / 1000:,.0f} km around, {2 * RADIUS_M / 1000:,.0f} km across\n")
    print("view            horizon   segments   per level (near..far)                all standing in")
    for name, altitude in (("standing 2 m", 2.0), ("hill 200 m", 200.0),
                           ("flight 10 km", 10_000.0), ("edge 100 km", 100_000.0)):
        runner = SisterRunner[tuple[Patch, U64]]("generate")
        streamer = Streamer(SEED, runner, local_server(SEED))
        start = time.perf_counter()
        streamer.update(FACE_STEPS // 2, FACE_STEPS // 2, altitude)
        while not streamer.settled:
            if streamer.pump().refused:
                raise RuntimeError("client and server disagree on the land")
            time.sleep(0)
        elapsed = (time.perf_counter() - start) * 1000
        levels = Counter(level for level, _, _ in streamer.live)
        spread = " ".join(f"{levels[i]:4d}" for i in range(len(STRIDES)))
        print(f"{name:14} {horizon_m(altitude) / 1000:6.0f} km {len(streamer.live):10d}   {spread}  {elapsed:9.1f} ms")

    runner = SisterRunner[tuple[Patch, U64]]("generate")
    streamer = Streamer(SEED, runner, local_server(SEED))
    x, y, way = 15_000 * STEPS_PER_M, 2 * FACE_STEPS // 5, (-1, 0)
    planned, uploaded, dropped = 0, 0, 0
    for _ in range(3000):  # 5 minutes at 10 updates/s, 100 m/s west off the edge of face 0
        x, y, turn = home(x + way[0] * 10 * STEPS_PER_M, y + way[1] * 10 * STEPS_PER_M)
        way = turned(*way, turn)
        planned += streamer.update(x, y, 2.0)
        while True:
            change = streamer.pump()
            uploaded += len(change.props)
            dropped += len(change.retired)
            if streamer.settled:
                break
            time.sleep(0)
    print(f"\nran 30 km west over the edge of a face: {planned} re-plans, {uploaded} props up, "
          f"{dropped} retired, {len(streamer.live)} live")
    jobs = timer_tallies()[f"{OWNER}.generate"]
    print(f"type_sis <I>: {jobs.count} jobs, median {jobs.quantile(0.5) * 1000:.1f} ms, "
          f"worst {jobs.worst * 1000:.1f} ms")


if __name__ == "__main__":
    main()
