"""Summarize two inspection rounds. by maps seat names to reports keyed
by round number. Each report has a findings dict mapping issue IDs to
strings. Round 1 lists the original IDs with their severities. Round 2
may be absent or report statuses for any subset of the original IDs.
At least one seat has both rounds. Each seat has a round 1 report.

R1 Flag the names of all seats without a round 2 report.
R2 Count each recognized round 2 status separately for its seat.
R3 List unknown round 2 statuses as ID=status in that seat's unreadable list.
R4 Among IDs with recognized round 2 statuses, keep all except fixed in
   that seat's still_open list.
R5 For seats with a round 2 report, include every original ID omitted
   from the report in still_open, even if the report lists no IDs.
R6 If a seat reports any worse statuses, flag its name and how many.
"""

# Inspection excerpt from revision 4b6df62 under the repository MIT license.
STATUSES = ("fixed", "better", "unchanged", "worse")


def summarize(by):
    first, last = 1, 2
    flags: list[str] = []
    if last != first:
        missing = [seat for seat, per in by.items() if first in per and last not in per]
        if missing:
            flags.append("No round " + str(last) + " report from: " + ", ".join(missing) + ". Their round 1 scores are not comparable progress.")

    recheck = []
    for seat, per in by.items():
        found = per.get(last, {}).get("findings", {}) if last != first else {}
        if not found:
            continue
        tally = {s: 0 for s in STATUSES}
        other = []
        for fid, status in found.items():
            if status in tally:
                tally[status] += 1
            else:
                other.append(f"{fid}={status}")
        open_ids = [fid for fid, status in found.items() if status in ("unchanged", "worse")]
        recheck.append({"seat": seat, **tally, "still_open": open_ids, "unreadable": other})
        if tally["worse"]:
            flags.append(f"{seat}: {tally['worse']} finding(s) got worse after the fixes.")

    return recheck, flags
