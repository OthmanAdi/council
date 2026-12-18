"""Summarize an unsorted batch of (probe ID, minute, value) readings.
IDs are strings, minutes are integers, and values are signed integers
or None for a lost sample. The reporting window has start < stop.

R1 Only the exact requested probe ID contributes.
R2 Include the start minute and exclude the stop minute.
R3 Retain one sample per minute, the last non-None value in input order.
   A minute with no valid value contributes nothing.
R4 mean is the arithmetic mean of the retained values rounded down toward
   negative infinity, or None without samples.
R5 latest is the retained value at the greatest minute, or None if empty.
R6 gap is the largest minute difference between consecutive retained
   samples in chronological order, or None with fewer than two samples.
"""


def summarize(rows, probe, start, stop):
    batch = {}
    for source, minute, value in rows:
        if source == probe and start <= minute < stop:
            batch[minute] = value
    samples = [(t, v) for t, v in sorted(batch.items()) if v is not None]
    deltas = [b[0] - a[0] for a, b in zip(samples, samples[1:])]
    return {
        "mean": sum(v for _, v in samples) // len(samples) if samples else None,
        "latest": samples[-1][1] if samples else None,
        "gap": max(deltas, default=None),
    }
