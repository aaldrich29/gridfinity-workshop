"""Shared geometry for the tool-tracing mats.

Every paper size uses its own block of ArUco ids (DICT_4X4_50), so a photo tells us which mat was
printed without asking the user. All values are mm, measured from the page's TOP-LEFT corner, portrait.
Marker order within a block: top-left, top-right, bottom-right, bottom-left.
"""
PAPERS = {                 # name: (width, height, first marker id)
    "letter":  (215.9, 279.4, 0),
    "a4":      (210.0, 297.0, 4),
    "legal":   (215.9, 355.6, 8),
    "a3":      (297.0, 420.0, 12),
    "tabloid": (279.4, 431.8, 16),
}
MARKER_DICT = "DICT_4X4_50"


def layout(paper):
    W, H, id0 = PAPERS[paper]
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
