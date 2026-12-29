"""Wo sich die Bauteile eines freien Modells berühren und ob jedes gehalten ist.

Reine Rechnung mit Quadern, ohne FreeCAD. Ein Quader ist {"corner", "axes", "sizes"}: Ecke,
drei Einheitsvektoren und die Maße entlang dieser Achsen in mm, gelesen aus dem gebauten Modell.

Geprüft wird nur die Lage, nicht die Tragfähigkeit.
"""

import math

# Technische Grenzen dieser Rechnung, keine Bauregeln und keine Normwerte.
CONTACT_MM = 2  # bis zu diesem Abstand berühren sich zwei Teile
MIN_SUPPORT_MM = 20  # kleinste Auflage, höchstens die halbe dünnste Seite der beiden Teile
NEAR_MM = 150  # so weit darunter gilt ein Pfosten als zu kurz

ROUNDING_MM = 0.01  # Rechenreste beim Vergleich der Auflage
TIE_MM = 0.5  # so nah beieinander gelten zwei Trennachsen als gleich gut
STANDING = math.sin(math.radians(60))  # Längsachse ab 60° steil: das Teil steht
SLOPED = math.sin(math.radians(10))  # ab hier zeigt eine Richtung deutlich nach oben
PLATE_MIN_MM = 300
PLATE_RATIO = 5
POST_RATIO = 3


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _move(point, direction, distance):
    return [p + distance * d for p, d in zip(point, direction)]


# --- Quader -----------------------------------------------------------------------


def _corners(box):
    """Die acht Ecken. Bit 0, 1 und 2 der Nummer: am Ende der ersten, zweiten, dritten Achse."""
    points = [box["corner"]]
    for axis, size in zip(box["axes"], box["sizes"]):
        points = points + [_move(point, axis, size) for point in points]
    return points


FACES = ((0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5))


def _grown(box, margin):
    """Quader, auf allen Seiten um `margin` größer."""
    corner = box["corner"]
    for axis in box["axes"]:
        corner = _move(corner, axis, -margin)
    return {"corner": corner, "axes": box["axes"], "sizes": [size + 2 * margin for size in box["sizes"]]}


def _clip(polygon, normal, limit):
    """Der Teil eines Vielecks, für den Punkt · normal ≤ limit gilt."""
    result = []
    for index, point in enumerate(polygon):
        before = polygon[index - 1]
        d0, d1 = dot(before, normal) - limit, dot(point, normal) - limit
        if (d0 > 0) != (d1 > 0):
            result.append([a + d0 / (d0 - d1) * (b - a) for a, b in zip(before, point)])
        if d1 <= 0:
            result.append(point)
    return result


def _common_points(a, b):
    """Eckpunkte des gemeinsamen Körpers zweier Quader. Jeder liegt auf einer Fläche von a oder b."""
    points = []
    for box, other in ((a, b), (b, a)):
        corners = _corners(box)
        for face in FACES:
            polygon = [corners[index] for index in face]
            for axis, size in zip(other["axes"], other["sizes"]):
                low = dot(other["corner"], axis)
                polygon = _clip(polygon, axis, low + size)
                polygon = _clip(polygon, [-v for v in axis], -low)
            points += polygon
    return points


def _span(points, axis, corner):
    """Kleinster und größter Abstand der Punkte von `corner` entlang der Achse."""
    values = [dot(point, axis) for point in points]
    zero = dot(corner, axis)
    return min(values) - zero, max(values) - zero


# --- Berührung zweier Quader ----------------------------------------------------------


def _outline(points, u, v):
    """Umriss der Punkte in der Ebene (u, v), gegen den Uhrzeigersinn."""
    flat = sorted((dot(point, u), dot(point, v)) for point in points)

    def half(items):
        chain = []
        for p in items:
            while len(chain) > 1 and ((chain[-1][0] - chain[-2][0]) * (p[1] - chain[-2][1])
                                      - (chain[-1][1] - chain[-2][1]) * (p[0] - chain[-2][0])) <= 1e-6:
                chain.pop()
            chain.append(p)
        return chain[:-1]

    return [[x, y, 0.0] for x, y in half(flat) + half(flat[::-1])]


def _edge_normals(polygon):
    """Nach außen zeigende Normalen der Kanten, jede mit einem Punkt der Kante."""
    for index, point in enumerate(polygon):
        before = polygon[index - 1]
        dx, dy = point[0] - before[0], point[1] - before[1]
        length = math.hypot(dx, dy)
        if length > 1e-6:
            yield [dy / length, -dx / length, 0.0], point


def _support_width(corners_a, corners_b, normal):
    """Kleinste Breite der gemeinsamen Fläche, wenn man beide Quader entlang `normal` projiziert.

    Ein geneigter Sparren berührt die Pfette nur in einer Linie, weil es keine Kerven gibt. Die
    reine Berührfläche wäre dort null, die Projektion nicht. Bei einer Kante bleibt sie null.
    """
    helper = [1.0, 0.0, 0.0] if abs(normal[0]) < 0.6 else [0.0, 1.0, 0.0]
    u = cross(normal, helper)
    length = math.sqrt(dot(u, u))
    u = [x / length for x in u]
    v = cross(normal, u)
    shared = _outline(corners_a, u, v)
    for outward, point in _edge_normals(_outline(corners_b, u, v)):
        shared = _clip(shared, outward, dot(point, outward))
    widths = [max(dot(point, outward) - dot(other, outward) for other in shared)
              for outward, point in _edge_normals(shared)]
    return min(widths, default=0.0)


def _touch_direction(a, b, corners_a, corners_b):
    """Trennachsen: (Richtung von a nach b, Überdeckung in mm) oder None ohne Berührung."""
    axes = [(axis, True) for axis in a["axes"] + b["axes"]]
    for first in a["axes"]:
        for second in b["axes"]:
            axis = cross(first, second)
            length = math.sqrt(dot(axis, axis))
            if length > 1e-3:  # sonst sind die Kanten parallel
                axes.append(([v / length for v in axis], False))
    found = []
    for axis, is_face in axes:
        in_a, in_b = [dot(p, axis) for p in corners_a], [dot(p, axis) for p in corners_b]
        ahead, behind = min(in_b) - max(in_a), min(in_a) - max(in_b)  # b liegt in Richtung der Achse, a liegt dort
        gap = max(ahead, behind)
        if gap > CONTACT_MM:
            return None
        found.append((gap, is_face, axis if ahead >= behind else [-v for v in axis]))
    best = max(gap for gap, _, _ in found)
    # Bei fast gleichem Abstand zuerst die Flächennormale, dann die steilste Richtung.
    gap, _, normal = max((item for item in found if item[0] >= best - TIE_MM),
                         key=lambda item: (item[1], round(abs(item[2][2]), 6), item[0]))
    return normal, -gap


def find_contact(a, b):
    """Berührung zweier Quader oder None.

    `normal` zeigt von a nach b, `width` ist die Größe der Auflage, `points` begrenzen den Ort,
    `crossing`: Beide Teile stecken bis über die Mitte ineinander, keines liegt oben.
    """
    corners_a, corners_b = _corners(a), _corners(b)
    direction = _touch_direction(a, b, corners_a, corners_b)
    if direction is None:
        return None
    normal, depth = direction
    # Der Ort ist der gemeinsame Körper beider Quader. Die Projektion allein wäre bei schrägen
    # Teilen viel länger als die Berührung.
    points = _common_points(_grown(a, CONTACT_MM), _grown(b, CONTACT_MM))
    if not points:
        return None
    thickest = max(high - low for low, high in (_span(corners, normal, [0, 0, 0]) for corners in (corners_a, corners_b)))
    return {"normal": normal, "width": _support_width(corners_a, corners_b, normal), "points": points,
            "crossing": depth > thickest / 2}


def find_contacts(boxes):
    """Alle Berührungen als {(i, j): Berührung} mit i < j."""
    hulls = []
    for box in boxes:
        corners = _corners(box)
        hulls.append([(min(p[k] for p in corners), max(p[k] for p in corners)) for k in range(3)])
    contacts = {}
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            if any(a[0] - b[1] > CONTACT_MM or b[0] - a[1] > CONTACT_MM for a, b in zip(hulls[i], hulls[j])):
                continue
            contact = find_contact(boxes[i], boxes[j])
            if contact:
                contacts[i, j] = contact
    return contacts
