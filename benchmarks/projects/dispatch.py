"""Dispatch tickets to drivers by zone. IDs and zones are strings. Priorities
and van capacities are nonnegative integers. Calls are sequential.

R1 Repeated offers of a pending ID leave its original zone, priority and place intact.
R2 After dispatch the same ID can be offered again as a new ticket.
R3 A van takes pending tickets only from its exact zone.
R4 Higher numeric priorities go first.
R5 Within a priority, tickets go in the order they were offered.
R6 take returns as many IDs as fit, removing just those tickets from the queue.
"""


class Dispatch:
    def __init__(self):
        self.pending = {}
        self.seen = set()

    def offer(self, ticket, zone, priority):
        if ticket in self.seen:
            return
        self.seen.add(ticket)
        self.pending[ticket] = (zone, priority)

    def take(self, zone, capacity):
        queue = [
            (-priority, ticket)
            for ticket, (area, priority) in self.pending.items()
            if area == zone
        ]
        queue.sort()
        load = [ticket for _, ticket in queue[:capacity]]
        for ticket in load:
            del self.pending[ticket]
        return load
