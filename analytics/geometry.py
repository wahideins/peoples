"""Geometri 2D pada koordinat ternormalisasi (0-1)."""


def signed_side(p, a, b):
    """Positif bila p di sisi kiri garis a->b, negatif di kanan (rumus produk silang, tanpa normalisasi)."""
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def signed_distance(p, a, b):
    """Jarak bertanda p ke GARIS (tak hingga) a-b, dalam satuan koordinat."""
    length = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
    return signed_side(p, a, b) / length if length else 0.0


def along(p, a, b):
    """Posisi proyeksi p pada segmen a-b: 0 di a, 1 di b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = dx * dx + dy * dy
    return ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d if d else 0.0


def in_polygon(p, poly):
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside
