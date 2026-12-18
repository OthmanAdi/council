"""Historical tally excerpt for the missing-finding walkthrough."""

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
