"""Booklet quotes in integer cents. mono and color are nonnegative page
counts for ONE copy. Each order has 1..500 copies of 1..400 pages each.
duplex and bound are booleans. voucher is a nonnegative amount in cents.

R1 Ink costs 7 per monochrome page and 19 per color page, for all copies.
R2 Paper costs 4 per sheet. Print one page per side, on one side or both
   (duplex). Each copy starts on a fresh sheet.
R3 Binding costs 35 per copy when requested and zero otherwise.
R4 Rebate is 10% of ink for orders of at least 100 printed pages across
   all copies, rounded to the nearest cent with halves up. Otherwise zero.
R5 Credit used is the smaller of the voucher and the sum of the quoted
   ink, paper and binding charges less the quoted rebate.
R6 Total is the sum of the three returned charges minus the two returned
   deductions, floored at zero.
"""


def quote(mono, color, copies, duplex=False, bound=False, voucher=0):
    pages = (mono + color) * copies
    ink = (7 * mono + 19 * color) * copies
    sheets = (pages + 1) // 2 if duplex else pages
    paper = 4 * sheets
    binding = 35 * copies if bound else 0
    subtotal = ink + paper + binding
    rebate = round(ink / 10) if pages >= 100 else 0
    credit = min(voucher, subtotal)
    return {
        "ink": ink,
        "paper": paper,
        "binding": binding,
        "rebate": rebate,
        "credit": credit,
        "total": max(0, subtotal - credit - rebate),
    }
