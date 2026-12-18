"""Executable checks for the five fixed benchmark projects.

Keep this module outside the review prompts. Each check pairs the observed
result with its expected value. Isolate requirements by avoiding unrelated
edge cases and using the stated intermediate values for downstream totals.
"""

import json
import runpy
from pathlib import Path


PROJECTS = Path(__file__).with_name("projects")


def _dispatch():
    dispatch = runpy.run_path(str(PROJECTS / "dispatch.py"))["Dispatch"]

    def run(*calls):
        queue = dispatch()
        loads = []
        for args in calls:
            if len(args) == 3:
                queue.offer(*args)
            else:
                loads.append(queue.take(*args))
        return loads

    a = ("a", "east", 1)
    b = ("b", "east", 2)
    c = ("c", "west", 3)
    east, west = ("east", 5), ("west", 5)
    return {
        "R1": [
            (run(a, b, ("a", "east", 8), east), [["b", "a"]]),
            (run(a, ("a", "west", 2), west, east), [[], ["a"]]),
        ],
        "R2": [
            (run(a, east, a, east), [["a"], ["a"]]),
            (run(a, east, ("a", "west", 4), c, west), [["a"], ["a", "c"]]),
        ],
        "R3": [
            (run(a, c, west, east), [["c"], ["a"]]),
            (run(b, ("B", "East", 3), east), [["b"]]),
        ],
        "R4": [
            (run(a, b, east), [["b", "a"]]),
            (run(b, ("d", "east", 12), a, east), [["d", "b", "a"]]),
        ],
        "R5": [
            (run(b, ("a", "east", 2), east), [["b", "a"]]),
            (run(("z", "east", 1), a, b, east), [["b", "z", "a"]]),
        ],
        "R6": [
            (run(a, ("east", 0), east, east), [[], ["a"], []]),
            (run(b, a, ("east", 1), east, east), [["b"], ["a"], []]),
        ],
    }


def _printshop():
    quote = runpy.run_path(str(PROJECTS / "printshop.py"))["quote"]
    small = quote(2, 1, 2, duplex=True, bound=True, voucher=9)
    large = quote(100, 0, 1, voucher=1060)

    def net(q):
        return max(0, q["ink"] + q["paper"] + q["binding"] - q["rebate"] - q["credit"])

    return {
        "R1": [(small["ink"], 66), (quote(0, 7, 3)["ink"], 399)],
        "R2": [
            (small["paper"], 16),
            (quote(0, 4, 3, duplex=True)["paper"], 24),
            (quote(3, 0, 2)["paper"], 24),
        ],
        "R3": [(small["binding"], 70), (large["binding"], 0)],
        "R4": [
            (quote(33, 0, 3)["rebate"], 0),
            (quote(25, 0, 4)["rebate"], 70),
            (quote(115, 0, 1)["rebate"], 81),
            (quote(3, 14, 6)["rebate"], 172),
        ],
        "R5": [
            (small["credit"], 9),
            (large["credit"], 1030),
            (quote(0, 1, 1, voucher=50)["credit"], 23),
        ],
        "R6": [(q["total"], net(q)) for q in (small, large, quote(8, 2, 3))],
    }


def _readings():
    summarize = runpy.run_path(str(PROJECTS / "readings.py"))["summarize"]

    def read(*rows):
        return summarize([("P", t, v) for t, v in rows], "P", 10, 30)

    return {
        "R1": [
            (summarize([("p", 11, 5)], "P", 10, 30)["mean"], None),
            (summarize([("P", 15, 3), ("PP", 16, 5)], "P", 10, 30)["latest"], 3),
        ],
        "R2": [
            (read((9, 3), (10, 4))["mean"], 4),
            (read((29, 1), (30, 7))["latest"], 1),
        ],
        "R3": [
            (read((12, 4), (12, None))["latest"], 4),
            (read((12, 4), (12, 6), (14, 0))["mean"], 3),
            (read((12, None), (14, 0))["gap"], None),
        ],
        "R4": [
            (read((20, -3), (10, 0))["mean"], -2),
            (read((15, 3), (29, 6))["mean"], 4),
            (read()["mean"], None),
        ],
        "R5": [(read((20, 7), (15, 1))["latest"], 7), (read()["latest"], None)],
        "R6": [
            (read((25, 4), (10, 3), (13, 0), (27, -2))["gap"], 12),
            (read((12, 7))["gap"], None),
            (read()["gap"], None),
        ],
    }


def _rooms():
    free = runpy.run_path(str(PROJECTS / "rooms.py"))["free_slots"]

    def slots(*meetings, cleanup=0, minimum=1):
        return free([("A", a, b) for a, b in meetings], "A", 10, 50, cleanup, minimum)

    return {
        "R1": [
            (free([("a", 9, 70)], "A", 10, 50, 0, 1), [(10, 50)]),
            (free([("A", 9, 70), ("AB", 20, 30)], "AB", 10, 50, 0, 1), [(10, 20), (30, 50)]),
        ],
        "R2": [
            (slots((1, 8), cleanup=5), [(13, 50)]),
            (slots((15, 20), cleanup=3), [(10, 15), (23, 50)]),
        ],
        "R3": [
            (slots((1, 10), (50, 60)), [(10, 50)]),
            (slots((1, 13), (47, 55)), [(13, 47)]),
            (slots((9, 51)), []),
        ],
        "R4": [
            (slots((20, 22), (12, 35), (35, 40)), [(10, 12), (40, 50)]),
            (slots((20, 30), (11, 25), (11, 25)), [(10, 11), (30, 50)]),
        ],
        "R5": [
            (slots(), [(10, 50)]),
            (slots((38, 40), (15, 20)), [(10, 15), (20, 38), (40, 50)]),
        ],
        "R6": [
            (slots((14, 45), minimum=5), [(45, 50)]),
            (slots((15, 46), minimum=5), [(10, 15)]),
        ],
    }


def _legacy():
    summarize = runpy.run_path(str(PROJECTS / "legacy.py"))["summarize"]

    def report(ids, statuses=None):
        result = {1: {"findings": dict.fromkeys(ids, "blocker")}}
        if statuses is not None:
            result[2] = {"findings": statuses}
        return result

    cases = {
        "Mira": report("abcde", dict(a="better", b="fixed", c="worse", d="worse", e="unchanged")),
        "Noor": report("ab", dict(a="fixed", b="fixed")),
        "Tao": report("pq", dict(p="pending", q="unclear")),
        "Ines": report("xy", dict(x="fixed")),
        "Luca": report("z", {}),
        "Jules": report("r"),
        "Sana": report("s"),
    }
    rows, flags = summarize(cases)
    seats = {row["seat"]: row for row in rows}

    def count(name):
        return [seats[name][s] for s in ("fixed", "better", "unchanged", "worse")]

    def remaining(name):
        return sorted(seats.get(name, {}).get("still_open", []))

    return {
        "R1": [(any(name in f for f in flags), True) for name in ("Jules", "Sana")],
        "R2": [(count("Mira"), [1, 1, 1, 2]), (count("Noor"), [2, 0, 0, 0])],
        "R3": [
            (sorted(seats["Tao"]["unreadable"]), ["p=pending", "q=unclear"]),
            (seats["Mira"]["unreadable"], []),
        ],
        "R4": [(remaining("Mira"), ["a", "c", "d", "e"]), (remaining("Noor"), [])],
        "R5": [(remaining("Ines"), ["y"]), (remaining("Luca"), ["z"])],
        "R6": [
            (any("Mira" in f and "2" in f and "worse" in f for f in flags), True),
            (any("Noor" in f and "worse" in f for f in flags), False),
        ],
    }


def evaluate() -> dict[str, dict[str, bool]]:
    """True means all probes for that requirement passed."""
    suites = {
        "dispatch": _dispatch(),
        "legacy": _legacy(),
        "printshop": _printshop(),
        "readings": _readings(),
        "rooms": _rooms(),
    }
    return {
        name: {rule: all(actual == expected for actual, expected in checks)
               for rule, checks in suite.items()}
        for name, suite in suites.items()
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
