"""Shared geometry for the tool-tracing mats.

Every paper size uses its own block of ArUco ids (DICT_4X4_50), so a photo tells us which mat was
printed without asking the user. All values are mm, measured from the page's TOP-LEFT corner, portrait.
Marker order within a block: top-left, top-right, bottom-right, bottom-left.

The "_wide" mats (letter_wide, a4_wide) trade width for length so long tools fit on ordinary printer paper,
and carry printed millimetre rulers so a size can be read off the photo and the print scale checked.
"""
PAPERS = {                 # name: (width, height, first marker id)
    "letter":  (215.9, 279.4, 0),
    "a4":      (210.0, 297.0, 4),
    "legal":   (215.9, 355.6, 8),
    "a3":      (297.0, 420.0, 12),
    "tabloid": (279.4, 431.8, 16),
    "letter_wide": (215.9, 279.4, 20),   # "wide" mats: smaller markers in the corners, tool box runs the page's
    "a4_wide":     (210.0, 297.0, 24),   # full height between them, mm rulers on three sides (see layout())
}
WIDE = ("letter_wide", "a4_wide")
MARKER_DICT = "DICT_4X4_50"


def layout(paper):
    W, H, id0 = PAPERS[paper]
    if paper in WIDE:
        # Long tools on ordinary printer paper: a 235 mm caliper fits the 249 mm box on Letter (267 mm on A4),
        # where the standard Letter mat stops at 185 mm. The price is a narrower box (150 / 144 mm).
        # 'rulers' are printed OUTSIDE the box: two down the sides and one along the bottom, 1 mm ticks.
        M, inset = 20.0, 8.0
        markers = {id0: (inset, inset), id0 + 1: (W - inset - M, inset),
                   id0 + 2: (W - inset - M, H - inset - M), id0 + 3: (inset, H - inset - M)}
        zone = (inset + M + 5, inset, W - inset - M - 5, H - 22.0)
        blen = 10.0 * int((zone[2] - zone[0] - 8) // 10)
        bar = (zone[0] + 5, H - 19.0, blen)
        rulers = dict(side=(inset + M + 6, H - inset - M - 6), bottom=bar)
        return dict(paper=paper, page=(W, H), marker=M, markers=markers, zone=zone, bar=bar, rulers=rulers)
    M = 24.0 if W < 250 else 30.0          # marker black square
    inset = 9.0
    bot = H - 51.4 if M == 24 else H - 57.4  # top edge of the bottom markers
    markers = {id0: (inset, inset), id0 + 1: (W - inset - M, inset),
               id0 + 2: (W - inset - M, bot), id0 + 3: (inset, bot)}
    zone = (inset, inset + M + 5, W - inset, bot - 5)
    bar = ((W - 100) / 2, H - 20.4, 100.0)   # x, y, length of the 100 mm check bar
    return dict(paper=paper, page=(W, H), marker=M, markers=markers, zone=zone, bar=bar)


def paper_for_id(marker_id):
    for name, (_, _, id0) in PAPERS.items():
        if id0 <= marker_id < id0 + 4:
            return name
    return None
