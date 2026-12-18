"""Preregistered paired contract audit. No labels or expected counts live here."""
import re

PIN = "76d4aab304cfdd5839c1b7e5597bf094bc91da1d"
PROJECTS = ("dispatch", "printshop", "readings", "rooms", "legacy")
SEEDS = (173, 941)
ROLES = ("devil", "maintainability", "dx")
RULES = tuple("R" + str(i) for i in range(1, 7))


def question(source):
    return """Audit the following Python implementation against each numbered requirement.
For each one decide if the implementation satisfies it for all specified inputs (PASS)
or violates it (FAIL). Judge only those requirements. Do not review style or invent
requirements. Trace the code carefully. A failed requirement needs a specific input or
state, the expected result and the actual result. For a pass cite a supporting expression.
Return exactly six lines, one for each R1 through R6 in order.
Each line must start with the requirement ID, a space, PASS or FAIL, then a short reason.
For example: R7 FAIL input 4 should yield 8 but yields 7.
Do not include a preamble, table, code fences or a summary.

""" + source.strip()


def parse(text):
    """Allow common Markdown decoration, never guess a missing or duplicated vote."""
    found = {}
    for line in text.splitlines():
        clean = re.sub(r"[*`#]", "", line).strip()
        match = re.match(r"^(?:[-+]\s+|\d+[.)]\s+)?(R[1-6])[\s:|.-]+(PASS|FAIL)\b(.*)$",
                         clean, re.I)
        if match:
            rule, label, why = match.groups()
            rule = rule.upper()
            found[rule] = None if rule in found or not why.strip(" :-|.") else label.upper()
    return {r: found.get(r) for r in RULES}


def vote(ballots, rule):
    labels = [b[rule] for b in ballots]
    for label in ("PASS", "FAIL"):
        if labels.count(label) >= 2:
            return label
    return None
