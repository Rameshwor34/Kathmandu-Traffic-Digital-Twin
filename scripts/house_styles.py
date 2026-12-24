"""Assumed storeys and finishes for houses the map gives no details for.

Storeys come from a donor: a mapped house of similar footprint in a similarly dense neighbourhood. Colours, bare side walls,
set-back top floors and stair covers are illustrative. They imitate the usual look of the valley and describe no particular house.
"""
from collections import Counter

import numpy as np
import shapely as shp

HOUSES = {"yes", "house", "residential", "detached", "apartments", "terrace"}
AREA = np.array([25, 50, 80, 120, 200, 400])
DENSITY = np.array([.05, .12, .2, .3, .4])
STOREY = 3.0
FRONT = 16  # flag added to the style of a wall that faces a road
OLD, BARE, CEMENT = 5, 8, 14
PAINTS = np.array([1, 1, 1, 6, 13, 13, 9, 9, 10, 11, 11, 12, 15, 15, 3, 14])


def draw(ids, salt):
    """Repeatable number in 0..1 for each map id."""
    x = np.asarray(ids).astype(np.uint64) * np.uint64(0x9E3779B97F4A7C15) + np.uint64(salt * 0x51_7CC1B7)
    x ^= x >> np.uint64(31)
    x *= np.uint64(0xBF58476D1CE4E5B9)
    x ^= x >> np.uint64(27)
    return (x >> np.uint64(12)).astype(float) / 2**52


class Storeys:
    """Hot-deck table of mapped storeys by footprint area and share of land built over within about 150 m."""

    def __init__(self, centres, areas, kinds, levels):
        self.low = np.floor(centres.min(0) / 100).astype(int) - 1
        size = np.floor(centres.max(0) / 100).astype(int) - self.low + 2
        built = np.zeros(size)
        cell = np.floor(centres / 100).astype(int) - self.low
        np.add.at(built, tuple(cell.T), areas)
        self.share = np.zeros(size)
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                self.share[1:-1, 1:-1] += built[1+i:size[0]-1+i, 1+j:size[1]-1+j] / 90000
        good = np.array([k in HOUSES for k in kinds]) & (levels >= 1) & (levels < 20)
        group = self.group(areas[good], self.density(centres[good]))
        self.pools = {}
        for j in range(len(DENSITY) + 1):
            for i in range(len(AREA) + 1):
                pool, reach = np.empty(0), 0
                while len(pool) < 25:  # widen to neighbouring footprint sizes until there are enough donors
                    pool = np.sort(np.concatenate([levels[good][group == 10*j + k] for k in range(max(0, i-reach), min(6, i+reach) + 1)]))
                    reach += 1
                    if reach > 7:
                        pool = np.sort(levels[good])
                        break
                self.pools[10*j + i] = pool
        self.donors = int(good.sum())

    def density(self, centres):
        cell = np.clip(np.floor(centres / 100).astype(int) - self.low, 0, np.array(self.share.shape) - 1)
        return self.share[tuple(cell.T)]

    @staticmethod
    def group(areas, density):
        return 10*np.searchsorted(DENSITY, density, side="right") + np.searchsorted(AREA, areas, side="right")

    def pick(self, ids, areas, density):
        u = draw(ids, 1)
        return np.array([self.pools[g][int(v * len(self.pools[g]))] for g, v in zip(self.group(areas, density), u)])


def fronts(mid, normal, length, building, roads):
    """Walls that face the nearest road point. A building with none gets its longest wall."""
    wall, near = roads.query_nearest(shp.points(mid + normal*2), max_distance=16, all_matches=False)
    found = np.zeros(len(mid), bool)
    found[wall] = True
    toward = np.zeros_like(mid)
    toward[wall] = shp.get_coordinates(roads.geometries[near]) - mid[wall]
    size = np.maximum(np.linalg.norm(toward, axis=1), .01)
    front = found & (np.sum(toward*normal, axis=1) > .6*size) & (length > 1.5)
    have = np.zeros(building.max() + 1, bool)
    have[building[front]] = True
    order = np.lexsort((length, building))
    last = order[np.r_[building[order][1:] != building[order][:-1], True]]
    front[last[~have[building[last]]]] = True
    return front


def paint(ids, density):
    """Front and side styles of each house."""
    u, v, w = draw(ids, 2), draw(ids, 3), draw(ids, 4)
    front = PAINTS[(u * len(PAINTS)).astype(int)]
    brick = v < np.where(density > .4, .5, np.where(density > .12, .12, .4))
    front = np.where(brick, np.where((density > .4) & (w < .75), OLD, np.where(w < .5, 0, BARE)), front)
    side = np.where(brick, np.where(front == BARE, BARE, front), np.where(w < .55, BARE, front))
    return front, side


def on_top(polys, ids, away):
    """Set-back top storeys and stair covers. Returns (owner, polygon, height, base) with base 0 on the roof or STOREY above it."""
    rect = shp.get_coordinates(shp.oriented_envelope(polys)).reshape(-1, 5, 2)
    o, a, b = rect[:, 0], rect[:, 1] - rect[:, 0], rect[:, 3] - rect[:, 0]
    # Put the first axis across the front, the second away from the road.
    swap = abs(np.sum(a*away, axis=1))/np.linalg.norm(a, axis=1) > abs(np.sum(b*away, axis=1))/np.linalg.norm(b, axis=1)
    a[swap], b[swap] = b[swap], a[swap].copy()
    flip = np.sum(b*away, axis=1) < 0
    o = np.where(flip[:, None], o + b, o)
    b = np.where(flip[:, None], -b, b)
    wide, deep = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
    inner = shp.buffer(polys, -.3, join_style="mitre")

    def quad(x0, x1, y0, y1):
        p = lambda x, y: o + a*x[:, None] + b*y[:, None]  # noqa: E731
        return shp.polygons(np.stack([p(x0, y0), p(x1, y0), p(x1, y1), p(x0, y1)], axis=1))

    one, zero = np.ones(len(o)), np.zeros(len(o))
    big = (wide > 4) & (deep > 5)
    back = big & (draw(ids, 5) < .35)
    room = shp.intersection(inner, quad(zero, one, one*(.35 + .25*draw(ids, 6)), one))
    left = np.where(draw(ids, 7) < .5, 0, 1 - np.minimum(1, 3.0/wide))
    y = np.minimum(1, 3.6/deep)
    stairs = shp.intersection(inner, quad(left, left + np.minimum(1, 3.0/wide), 1 - y, one))
    lid = big & (draw(ids, 8) < .7)
    out = []
    for keep, shape, height, base, least in ((back, room, STOREY, 0*one, 12), (lid, stairs, 2.4, np.where(back, STOREY, 0), 5)):
        good = np.flatnonzero(keep & (shp.get_type_id(shape) == 3) & (shp.area(shape) > least))
        out.append((good, shape[good], np.full(len(good), height), base[good]))
    return [np.concatenate(v) for v in zip(*out)]


def summary(levels):
    return {str(k): int(v) for k, v in sorted(Counter(np.round(levels).astype(int)).items())}
