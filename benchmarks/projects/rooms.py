"""Find free intervals for one meeting room. A booking is (room, start, end).
Room names are strings. Time is in integer minutes. All intervals are
nonempty and half open. cleanup >= 0 and minimum >= 1.

R1 Only bookings whose room name matches exactly consume time.
R2 Each booking blocks another cleanup minutes after its end, even if the
   meeting itself finished before opening.
R3 Restrict the search to [opening, closing), clipping blocked time to it.
R4 Unsorted, overlapping, adjacent or nested blocks occupy their union.
R5 Return the maximal free intervals in chronological order as (start, end).
R6 Keep only intervals at least minimum minutes long.
"""


def free_slots(bookings, room, opening, closing, cleanup, minimum):
    busy = sorted(
        (max(opening, start), min(closing, end + cleanup))
        for name, start, end in bookings
        if name == room
    )
    slots = []
    cursor = opening
    for left, right in busy:
        if left >= right:
            continue
        if left - cursor >= minimum:
            slots.append((cursor, left))
        cursor = max(cursor, right)
    if closing - cursor >= minimum:
        slots.append((cursor, closing))
    return slots
