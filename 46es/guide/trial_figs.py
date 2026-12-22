"""Pictures of the order 1 test pieces and of how they go together (SVG).

The shapes are the solids of tools/coupon_v5.py and tools/mate_v5.py: the same lists of plan shapes and heights that the
generator checks against the CAD bodies, moved into the same positions as coupon_v5.check_fits. Nothing is drawn by hand
except labels, arrows and the loose hardware (magnets, screws, nut, insert).

The 3D views are orthographic and drawn from horizontal slabs, bottom slab first: seen from above, a lower slab never
hides a higher one, so painting in that order is exact.
"""
import json
import math
from pathlib import Path

from shapely.affinity import affine_transform, rotate, scale, translate
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.prepared import prep

import diagrams as d                        # sets the path of tools/
import coupon_v5 as cp
import mate_v5
import seam_v5

ROOT = Path(__file__).resolve().parent.parent
COUPON, MATE, TAB = '#a9c6e8', '#b5d69a', '#dfe9ee'
EDGE, INK = '#3c4852', '#1a2128'
STEEL, BRASS, MAGNET = '#59636c', '#d9a640', '#8c959d'
LAP_NAMES = {'MID': '가운데', 'REAR': '뒤'}
SMOOTH = 0.06                                # mm: facets of the round walls
LIGHT = (-0.45, -0.75)                       # plan direction the light comes from


def values():
    return cp.with_params(json.loads((ROOT / 'inspection/data/seam-v5-baseline.json').read_text(encoding='utf-8'))['values'])


def shade(color, f):
    rgb = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    return '#' + ''.join(f'{max(0, min(255, round(c * f))):02x}' for c in rgb)


def polygons(shape):
    parts = getattr(shape, 'geoms', [shape])
    return [p for p in parts if p.geom_type == 'Polygon' and p.area > 1e-3]


def cylinder(x, y, d, z0, z1):
    return [('add', (x, y, d), z0, z1)]


def lifted(items, dz):
    return cp._place(items, lambda s: s, lambda z: z + dz)


def stroke(pts, color=EDGE, width=.9):
    return '<path d="M{}" fill="none" stroke="{}" stroke-width="{}" stroke-linecap="round"/>'.format(
        'L'.join(f'{x:.1f},{y:.1f}' for x, y in pts), color, width)


class View:
    """Orthographic view from azimuth `az` (0 = from -Y, counterclockwise) and elevation `el`, in degrees."""

    def __init__(self, az, el, S):
        self.a, self.S = math.radians(-az), S
        self.k, self.h = math.sin(math.radians(el)), math.cos(math.radians(el))
        self.lo, self.hi, self.body = [1e9, 1e9], [-1e9, -1e9], []

    def P(self, x, y, z):
        u = x * math.cos(self.a) - y * math.sin(self.a)
        v = x * math.sin(self.a) + y * math.cos(self.a)
        p = (u * self.S, -(v * self.k + z * self.h) * self.S)
        self.lo = [min(a, b) for a, b in zip(self.lo, p)]
        self.hi = [max(a, b) for a, b in zip(self.hi, p)]
        return p

    def depth(self, x, y):
        return x * math.sin(self.a) + y * math.cos(self.a)

    def add(self, *svg):
        self.body += svg

    def solid(self, parts):
        """parts = [(items, colour)], all opaque and drawn together."""
        parts = [([(op, mate_v5.plan(s).simplify(SMOOTH), a, b) for op, s, a, b in items], color) for items, color in parts]
        cuts = sorted({round(z, 4) for items, _ in parts for _, _, a, b in items for z in (a, b)})
        below = [Polygon()] * len(parts)
        slabs = []                                                          # per slab: [(svg, screen outline)]
        sections = [[unary_union(polygons(cp._section(items, (a + b) / 2))) for items, _ in parts] for a, b in zip(cuts, cuts[1:])]
        for i, (z0, z1) in enumerate(zip(cuts, cuts[1:])):
            walls, drawn = [], []
            slabs.append(drawn)
            for j, (_, color) in enumerate(parts):
                old = prep(below[j].boundary.buffer(0.02) if not below[j].is_empty else Polygon())
                for g in polygons(sections[i][j]):
                    g = g.simplify(SMOOTH)
                    for ring, ccw in [(g.exterior, True)] + [(r, False) for r in g.interiors]:
                        pts = list(ring.coords)[:-1]
                        if ring.is_ccw != ccw:
                            pts.reverse()
                        for k, a in enumerate(pts):
                            b, c = pts[(k + 1) % len(pts)], pts[(k + 2) % len(pts)]
                            n = (b[1] - a[1], a[0] - b[0])
                            size = math.hypot(*n) or 1
                            if self.depth(*n) >= -1e-9:                    # faces away from the viewer
                                continue
                            turn = abs(math.degrees(math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0]))) % 360
                            corner = 30 < turn < 330
                            light = 0.70 + 0.16 * (n[0] * LIGHT[0] + n[1] * LIGHT[1]) / size
                            fresh = not old.contains(Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
                            walls.append((self.depth((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), a, b, shade(color, light), corner, fresh))
            for _, a, b, fill, corner, fresh in sorted(walls, key=lambda w: -w[0]):
                q = [self.P(*a, z0), self.P(*b, z0), self.P(*b, z1), self.P(*a, z1)]
                edges = ([[q[1], q[2]]] if corner else []) + ([[q[0], q[1]]] if fresh else [])
                drawn.append(('<path d="M{}Z" fill="{}" stroke="{}" stroke-width=".5"/>'.format('L'.join(f'{x:.1f},{y:.1f}' for x, y in q), fill, fill)
                              + ''.join(stroke(e) for e in edges), Polygon(q).buffer(0)))
            for j, (_, color) in enumerate(parts):
                top = sections[i][j]
                if i + 1 < len(sections):
                    top = top.difference(sections[i + 1][j].buffer(0.004))
                for g in polygons(top):
                    if g.buffer(-0.02).is_empty:
                        continue
                    g = g.simplify(SMOOTH)
                    rings = [[self.P(*p, z1) for p in list(r.coords)[:-1]] for r in [g.exterior, *g.interiors]]
                    d = ''.join('M' + 'L'.join(f'{x:.1f},{y:.1f}' for x, y in ring) + 'Z' for ring in rings)
                    drawn.append((f'<path d="{d}" fill="{color}" fill-rule="evenodd" stroke="{EDGE}" stroke-width=".9" stroke-linejoin="round"/>',
                                  Polygon(rings[0], rings[1:]).buffer(0)))
            below = sections[i]
        keep, cover = [], Polygon()                                         # drop what the slabs above hide completely
        for drawn in reversed(slabs):
            hidden = prep(cover.buffer(0.3))
            keep.append([s for s, shape in drawn if not hidden.contains(shape)])
            cover = unary_union([cover] + [shape for _, shape in drawn]).simplify(0.05)
        self.body += [s for drawn in reversed(keep) for s in drawn]

    def glass(self, items, color, opacity=.62):
        start = len(self.body)
        self.solid([(items, color)])
        drawn = ''.join(self.body[start:])
        self.body[start:] = [f'<g opacity="{opacity}">{drawn}</g>']

    def note(self, at, s, dx=0, dy=0, size=16, color=INK, anchor='middle', weight=600):
        """A label beside the model point `at`, with a leader line when it stands away from it."""
        x, y = self.P(*at)
        lx, ly = x + dx, y + dy
        if math.hypot(dx, dy) > 14:
            f = max(0, 1 - 13 / abs(dy)) if dy else 1
            self.add(stroke([(x, y), (x + dx * f, y + dy * f)], color, 1.3), f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" fill="{color}"/>')
        width = sum(1.0 if ord(ch) > 0x2000 else .58 for ch in s) * size
        x0 = lx - width * dict(start=0, middle=.5, end=1)[anchor]
        self.lo = [min(self.lo[0], x0), min(self.lo[1], ly - size * .7)]
        self.hi = [max(self.hi[0], x0 + width), max(self.hi[1], ly + size * .7)]
        self.add(d.text(lx, ly, s, size, color, anchor, weight, extra=' paint-order="stroke" stroke="#fff" stroke-width="4" stroke-linejoin="round"'))

    def drop(self, at, z0, z1, z2=None):
        """Arrow straight down at the plan point `at` from z0 to z1, then a dashed line on to z2."""
        a, b = self.P(*at, z0), self.P(*at, z1)
        if z2 is not None:
            e = self.P(*at, z2)
            self.add(f'<path d="M{b[0]:.1f},{b[1]:.1f}L{e[0]:.1f},{e[1]:.1f}" stroke="{d.RISK}" stroke-width="2" stroke-dasharray="5 4"/>')
        self.add(d.arrow(*a, *b, d.RISK, 4, 13))

    def svg(self, label, margin=14):
        x, y = self.lo[0] - margin, self.lo[1] - margin
        w, h = self.hi[0] - self.lo[0] + 2 * margin, self.hi[1] - self.lo[1] + 2 * margin
        return d.svg(w, h, f'<g transform="translate({-x:.1f},{-y:.1f})">{"".join(self.body)}</g>', label)


def section(items, line):
    """Rectangles (s0, s1, z0, z1) where the vertical plane through `line` cuts the solid; s runs along the line."""
    out = []
    cuts = sorted({round(z, 4) for _, _, a, b in items for z in (a, b)})
    path = LineString(line)
    for z0, z1 in zip(cuts, cuts[1:]):
        hit = cp._section(items, (z0 + z1) / 2).intersection(path)
        for g in getattr(hit, 'geoms', [hit]):
            if g.geom_type == 'LineString' and g.length > 1e-3:
                s = sorted(path.project(Point(p)) for p in (g.coords[0], g.coords[-1]))
                out.append((*s, z0, z1))
    return out


def cut_shape(items, line):
    return unary_union([box(s0, z0, s1, z1) for s0, s1, z0, z1 in section(items, line)])


def placed():
    """The pieces in the positions of coupon_v5.check_fits: seam and cover (plate end up), rest and stack (mount end down)."""
    v = values()
    parts, mate = cp.solids(v), mate_v5.items()
    coupon, tab = parts[cp.COUPON], parts[cp.TAB]
    T, t, top, (X, Y) = v['SMP_T'], v['SMP_tab_T'], mate_v5.TOP_Z, cp.COUPON_AT
    out = dict(values=v, coupon=coupon, tab=tab, mate=mate, T=T, top=top)

    ax, ay = mate_v5.from_plate(seam_v5.R_EDGE_X, seam_v5.TAB_Y[0])
    bx, by = cp._seam_to_coupon(seam_v5.R_EDGE_X, seam_v5.TAB_Y[0], cp.SEAM_R_U0['S1'])
    out['coupon_seam'] = cp._place(coupon, lambda s: translate(s, ax - bx, ay - by), lambda z: z + top - T)
    (ax, ay), (bx, by) = (mate_v5.on_rail(seam_v5.R_EDGE_X, seam_v5.TAB_Y[0]),
                          cp._seam_to_coupon(seam_v5.R_EDGE_X, seam_v5.TAB_Y[0], cp.LAP_U0))
    out['coupon_laps'] = cp._place(coupon, lambda s: translate(rotate(s, 90, origin=(bx, by)), ax - bx, ay - by), lambda z: z + top - T)
    (x0, y0), (x1, y1) = cp._cover_to_tab(*cp.BOSS_AT), mate_v5.from_plate(*cp.BOSS_AT)
    out['tab_cover'] = cp._place(tab, lambda s: affine_transform(s, [0, 1, 1, 0, x1 - y0, y1 - x0]), lambda z: top + t - z)

    out['mate_down'] = cp._place(mate, lambda s: scale(s, -1, 1, origin=(mate_v5.REST_X, 0)), lambda z: top - z)
    out['coupon_rest'] = cp._place(coupon, lambda s: translate(s, mate_v5.REST_X - X - cp.FLANGE_X, mate_v5.rest_face() - Y), lambda z: z + top)
    centre = X + cp.HARDWARE['CB'][1], Y + cp.CB_Y
    at = 2 * mate_v5.REST_X - mate_v5.insert_x(1), mate_v5.INSERT_Y
    out['stack_at'] = at
    out['coupon_stack'] = cp._place(coupon, lambda s: translate(rotate(s, 180, origin=centre), at[0] - centre[0], at[1] - centre[1]), lambda z: z + top)
    return out


def cut_view(pieces, line, window, S, label, notes=(), loose=(), size=15):
    """Section through `line`: pieces = [(items, colour)], window = (s0, s1, z0, z1), loose = [(rectangle or points, colour)]."""
    s0, s1, z0, z1 = window
    P = lambda s, z: (10 + (s - s0) * S, 10 + (z1 - z) * S)
    body, frame = [], box(s0, z0, s1, z1)
    for items, color in pieces:
        for g in polygons(cut_shape(items, line).intersection(frame)):
            path = ''.join('M' + 'L'.join('{:.1f},{:.1f}'.format(*P(*p)) for p in list(r.coords)[:-1]) + 'Z' for r in [g.exterior, *g.interiors])
            body.append(f'<path d="{path}" fill="{color}" fill-rule="evenodd" stroke="{EDGE}" stroke-width="1.3"/>')
    for (a, b, lo, hi), color in loose:
        body.append(d.box(*P(a, lo), *P(b, hi), fill=color, stroke=EDGE, width=1))
    for (s, z), words, (dx, dy), anchor in notes:
        x, y = P(s, z)
        if dx or dy:
            f = max(0, 1 - 12 / abs(dy)) if dy else 1
            body.append(stroke([(x, y), (x + dx * f, y + dy * f)], d.RISK, 1.4) + f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.8" fill="{d.RISK}"/>')
        body.append(d.text(x + dx, y + dy, words, size, INK, anchor, 600, extra=' paint-order="stroke" stroke="#fff" stroke-width="4" stroke-linejoin="round"'))
    return d.svg((s1 - s0) * S + 20, (z1 - z0) * S + 20, ''.join(body), label)


def along(line, point):
    return LineString(line).project(Point(point))


def part_panels(p):
    v, (X, Y), T = p['values'], cp.COUPON_AT, p['T']
    seats = {name: seam_v5.VARIANTS[name] for name in cp.SEAM_R_U0}
    a = View(18, 52, 5.4)
    a.solid([(p['coupon'], COUPON)])
    top = Y + cp.COUPON_W
    first, last = v['SMP_hole_min'], v['SMP_hole_min'] + (cp.COLUMNS - 1) * v['SMP_hole_step']
    hw = lambda key: X + sum(cp.HARDWARE[key]) / len(cp.HARDWARE[key])
    a.note((hw('M2'), Y + cp.HARDWARE_Y, T), 'M2', 0, -50)
    a.note((hw('M3'), Y + cp.HARDWARE_Y, T), 'M3', 0, -50)
    a.note((hw('CB'), Y + cp.CB_Y, T), 'M3 머리 자리', 0, -58)
    a.note((hw('LEGMAG'), Y + cp.HARDWARE_Y, T), '자석', 0, -50)
    for name, u0 in cp.SEAM_R_U0.items():
        x, y = cp._seam_to_coupon(*seats[name].screw, u0)
        a.note((x, y, T - seats[name].tab_T), name, 0, -58, 18, d.RISK, weight=700)
    for name, (_, (x, y), lap) in cp.lap_pockets().items():
        a.note((x, y, T - lap.tab_T), LAP_NAMES[name], 0, -84, 18, d.RISK, weight=700)
    a.note((X + 14, Y + cp.ROW_C_Y - 8.6, T), f'{first:g}', 0, 0, 14)
    a.note((X + 7 * v['SMP_pitch'] - 6, Y + cp.ROW_C_Y - 8.6, T), f'{last:g}', 0, 0, 14)
    a.note((X + 1.5, Y + 1.5, T), '깎인 모서리 = 가장 작은 쪽', 0, 92, 15, anchor='start')
    a.note((X + cp.FLANGE_X, Y, -2), '밑면의 홈(뒤 받침)', 20, 46, 15)

    b = View(110, 50, 5.6)
    b.solid([(p['mate'], MATE)])
    top = p['top']
    sx, sy = mate_v5.from_plate(*seam_v5.PRODUCTION.screw)
    b.note((sx, sy, top - 1.4), '이음 탭', -6, -56)
    b.note((*mate_v5.from_plate(*mate_v5.SO6), top), 'M3 머리 자리', 40, -62)
    b.note((*mate_v5.from_plate(mate_v5.STRIP_X0 + 8, 6), top), 'plate 끝', -30, 78, 18, d.RISK, weight=700)
    for (name, dots) in mate_v5.SEAT_DOTS.items():
        i = 'ABC'.index(name)
        offset = [o for n, _, o in mate_v5.ctrl_v5.trial_seats() if n == name][0]
        x, y = mate_v5.ctrl_v5.PCB_X + offset[0], mate_v5.ctrl_v5.PCB_Y + offset[1]
        b.note((x + 14, y + 9, top), f'{name}(점 {dots}개)' if dots else f'{name}(점 없음)', 40, -66, 16)
    rail = mate_v5.rail_box().bounds
    b.note((rail[2] - 2, (rail[1] + rail[3]) / 2 + 9, top), '이음 레일(탭 3개)', -90, 70, 18, d.RISK, weight=700)
    b.note((mate_v5.insert_x(0), mate_v5.INSERT_Y, top), 'mount 끝', 30, -58, 18, d.RISK, weight=700)
    b.note((mate_v5.insert_x(3), mate_v5.INSERT_Y, 1.5), '인서트 보스 4개', -30, 52, 15)
    b.note((mate_v5.REST_X, mate_v5.rest_face(), 5), '받침 블록', 20, 76, 15)

    c = View(28, 52, 13)
    c.glass(p['tab'], TAB, .9)
    t = v['SMP_tab_T']
    bx, by = cp._cover_to_tab(*cp.BOSS_AT)
    c.note((bx, by, t + v['TBD_cover_boss_H']), '보스', -30, -64)
    c.note((*cp._cover_to_tab(*cp.MAGNETS[0]), t), '다리 자석', 10, -76)
    c.note((*cp._cover_to_tab(*cp.RELIEF_AT), t - .6), '나사머리 피하는 홈', -10, 76)
    rib = cp._tab_box(cp.TAB_WIN_X[0], cp.TAB_Y1 - cp.TAB_RIB_W, cp.TAB_WIN_X[1], cp.TAB_Y1).centroid
    c.note((rib.x, rib.y, t), f'얇은 살 {cp.TAB_RIB_W:g}', 30, -40)
    return [(a.svg('B 쿠폰'), 'B 쿠폰(검정). plate에 파는 자리를 모았다. S1·S2·S3과 가운데·뒤는 이음 포켓이고, 구멍은 깎인 모서리에서 멀수록 크다.'),
            (b.svg('결합 시험편'), '결합 시험편(검정). 한 부품이며 떼어 쓰지 않는다. 양 끝, 이음 레일, 가운데 세 자리를 따로 시험한다.'),
            (c.svg('보스 탭'), '보스 탭(투명). 커버의 한 조각이다. 로고가 있는 면이 커버의 윗면이다.')]


def seam_view(p):
    a = View(62, 46, 5.2)
    up = 16
    a.solid([(p['coupon_seam'], COUPON), (lifted(p['mate'], up), MATE)])
    sx, sy = mate_v5.from_plate(*seam_v5.PRODUCTION.screw)
    top = p['top']
    a.drop((sx, sy), top + up - 5, top - 2)
    a.note((sx, sy, top - 2.4), 'S1', -62, 34, 25, d.RISK, weight=700)
    hold = mate_v5.from_plate(mate_v5.STRIP_X0 + 9, 9)
    a.note((*hold, top + up), '여기를 잡는다', -40, -96, 25, d.ACCENT, weight=700)
    a.note((mate_v5.insert_x(1), mate_v5.INSERT_Y, top + up), '✕ 이 끝을 잡고 누르지 않는다', -110, -64, 24, d.RISK)
    x0, y0, x1, y1 = mate_v5.rail_box().bounds
    a.note(((x0 + x1) / 2, (y0 + y1) / 2 + 4, top + up), '✕ 레일도 손잡이로 쓰지 않는다', 20, 130, 24, d.RISK)
    return a.svg('결합 시험편의 탭을 B 쿠폰의 S1 포켓에 내린다')


def laps_view(p):
    a = View(62, 46, 5.2)
    up, top = 16, p['top']
    a.solid([(p['coupon_laps'], COUPON), (lifted(p['mate'], up), MATE)])
    laps = {name: (mate_v5.on_rail(*at), tab_T) for name, _, at, tab_T, *_ in mate_v5.rail_laps()}
    for name, label in (('FRONT', '① S1'), ('REAR', '② 뒤'), ('MID', '③ 가운데')):
        (x, y), tab_T = laps[name]
        a.drop((x, y), top + up - 5, top - 2)
        a.note((x, y, top - tab_T), label, 60, 60, 25, d.RISK, 'start', weight=700)
    x0, y0, x1, y1 = mate_v5.rail_box().bounds
    a.note(((x0 + x1) / 2, (laps['FRONT'][0][1] + laps['MID'][0][1]) / 2, top + up), '이음 레일을 잡는다', -190, 40, 25, d.ACCENT, weight=700)
    a.note((mate_v5.ctrl_v5.PCB_X + 3, (y0 + y1) / 2 - 18, top + up), '✕ 스냅 암은 누르지 않는다', -90, -84, 24, d.RISK)
    return a.svg('결합 시험편의 이음 레일을 B 쿠폰의 S1, 가운데, 뒤 포켓에 한 번에 내린다')


def cover_views(p):
    v, top = p['values'], p['top']
    a = View(62, 46, 9)
    x0 = p['coupon_seam'][0][1].bounds[0]
    near = box(x0 - 5, -230, x0 + v['SMP_margin'] + 3 * v['SMP_pitch'], mate_v5.STRIP_AT[1] + 3)      # three switch holes and the plate end
    end = near.difference(box(mate_v5.RAIL_X0 - 1, -230, 1e3, 1e3))                                     # without the seam rail beside it
    crop = lambda items, area=near: [(op, mate_v5.plan(s).intersection(area), z0, z1) for op, s, z0, z1 in items]
    up = 13
    a.solid([(crop(p['mate'], end), MATE), (crop(p['coupon_seam']), COUPON)])
    seam_at, so, leg = (mate_v5.from_plate(*q) for q in (seam_v5.PRODUCTION.screw, mate_v5.SO6, mate_v5.LEGMAG_AT))
    cb = top - seam_v5.PRODUCTION.cb_D
    a.solid([(cylinder(*seam_at, seam_v5.SCREW_HEAD_D, cb, cb + seam_v5.SCREW_HEAD_H), STEEL)])
    a.solid([(cylinder(*leg, 3, top - 2, top), MAGNET)])
    a.glass(lifted(p['tab_cover'], up), TAB, .72)
    a.drop((so[0] + 14, so[1]), top + up - 1, top + 2)
    a.note((*seam_at, cb + 1.3), f'M2×{seam_v5.SCREW_L:g}으로 조인 이음', -70, 80, 20)
    a.note((*leg, top), '다리 자석', 60, 66, 20)

    line = [mate_v5.from_plate(*q) for q in ((mate_v5.LEGMAG_AT[0] - 6, mate_v5.LEGMAG_AT[1]), mate_v5.LEGMAG_AT, mate_v5.SO6,
                                             seam_v5.PRODUCTION.screw, (seam_v5.PRODUCTION.screw[0] + 9, seam_v5.PRODUCTION.screw[1]))]
    s = [along(line, q) for q in (leg, so, seam_at)]
    m = seam_v5.PRODUCTION
    nut = top - v['SMP_T'] + seam_v5.VARIANTS['S1'].nut_D
    boss = top - v['TBD_cover_boss_H']
    b = cut_view([(p['mate'], MATE), (p['coupon_seam'], COUPON), (p['tab_cover'], TAB)], line, (0, LineString(line).length, 0.5, 18.5), 17,
                 '커버가 앉은 모습의 단면',
                 [((s[0], top), '자석끼리 붙는다', (-10, -140), 'middle'), ((s[1], boss + .7), '보스가 머리 자리에 들어간다', (-70, -152), 'middle'),
                  ((s[2], cb + seam_v5.SCREW_HEAD_H + .3), '머리에 닿지 않는다', (10, -128), 'middle')],
                 [((s[0] - 1.5, s[0] + 1.5, top - 2, top), MAGNET), ((s[0] - 1.5, s[0] + 1.5, top + .1, top + 2.1), MAGNET),
                  ((s[1] - 1.5, s[1] + 1.5, boss, boss + 2), MAGNET),
                  ((s[2] - 1, s[2] + 1, cb - seam_v5.SCREW_L, cb), STEEL),
                  ((s[2] - seam_v5.SCREW_HEAD_D / 2, s[2] + seam_v5.SCREW_HEAD_D / 2, cb, cb + seam_v5.SCREW_HEAD_H), STEEL),
                  ((s[2] - seam_v5.REF_NUT_AF / 2, s[2] - 1, nut - seam_v5.NUT_H, nut), STEEL), ((s[2] + 1, s[2] + seam_v5.REF_NUT_AF / 2, nut - seam_v5.NUT_H, nut), STEEL)])
    return a.svg('조인 이음 위에 보스 탭을 얹는다'), b


def rest_views(p):
    a = View(-28, 34, 5.6)
    up = 15
    a.solid([(p['mate_down'], MATE), (lifted(p['coupon_rest'], up), COUPON)])
    x, y = mate_v5.REST_X, mate_v5.rest_face()
    a.drop((x, y + 1), p['top'] + up - 2.5, p['top'] + 1)
    a.note((x - 3.5, y, p['top'] + up - 2.8), 'B 쿠폰 밑면의 홈', -170, 46, 24)
    a.note((x + 6.5, y + 3.2, 7), '받침 블록', 170, -40, 24)
    s = 8
    views = []
    for dx, words in ((5, (((s + 1.2, 4.95), '틈 없이 앉는다', (74, 58), 'start'),)),
                      (0, (((s + 1, 6.49), '틈이 남는다', (74, 80), 'start'),))):
        line = [(x + dx, y - 8), (x + dx, y + 16)]
        views.append(cut_view([(p['mate_down'], MATE), (p['coupon_rest'], COUPON)], line, (3, 21, -.5, 14), 20, words[0][1], words, size=22))
    return (a.svg('B 쿠폰의 뒤 홈을 받침 블록에 내린다'), *views)


def stack_views(p):
    v, top = p['values'], p['top']
    x, y = p['stack_at']
    head = top + p['T'] - v['TBD_so_cb_D']                      # counterbore floor
    a = View(-28, 40, 5.6)
    up = 15
    a.solid([(p['mate_down'], MATE), (cylinder(x, y, 5, 4, top + .01), BRASS), (lifted(p['coupon_stack'], up), COUPON)])
    a.solid([(cylinder(x, y, 3, head + up + 12, head + up + 22) + cylinder(x, y, 5.7, head + up + 22, head + up + 23.65), STEEL)])
    a.drop((x, y), head + up + 11, head + up + 3, top + up)
    a.note((x, y, head + up + 23.6), 'M3×10', 74, -30, 24)
    a.drop((x, y), top + up - 1, top + 1)
    a.note((x + 1.9, y, top), '인서트', 150, 12, 24)
    line = [(x, y - 9), (x, y + 13)]
    s = 9
    bore = 1.5
    b = cut_view([(p['mate_down'], MATE), (p['coupon_stack'], COUPON)], line, (0, 22, -2.6, 17), 20, 'M3×10 적층 단면',
                 [((s + 1.5, top), '틈 없이 붙는다', (112, -150), 'middle'), ((s - 2, 6), '인서트', (-110, -190), 'middle'),
                  ((s, head - 10), '0.5쯤 나온다', (60, 22), 'start')],
                 [((s - 2.5, s - bore, 4, 8), BRASS), ((s + bore, s + 2.5, 4, 8), BRASS), ((s - bore, s + bore, head - 10, head), STEEL),
                  ((s - 2.85, s + 2.85, head, head + 1.65), STEEL)])
    return a.svg('B 쿠폰을 인서트 보스에 M3×10으로 조인다'), b


def groups():
    """{diagram id: [(svg, caption)]} for diagrams.build."""
    p = placed()
    cover, rest, stack = cover_views(p), rest_views(p), stack_views(p)
    return {
        'trial-parts': part_panels(p),
        'trial-seam': [(seam_view(p), '탭을 S1에 위에서 내린다. S2와 S3도 같은 방법이다. plate 끝을 잡고 누른다.')],
        'trial-laps': [(laps_view(p), '레일의 탭 3개를 S1, 가운데, 뒤 포켓에 한 번에 내린다. 숫자는 M2×6을 조이는 순서다.')],
        'trial-cover': [(cover[0], '조인 이음 위에 보스 탭을 얹는다. 로고가 있는 면이 위로 온다.'), (cover[1], '다 앉은 모습(나사와 자석을 지나게 자름).')],
        'trial-rest': [(rest[0], '결합 시험편을 뒤집어 놓고, B 쿠폰의 홈을 받침 블록에 내린다.'), (rest[1], '홈 옆을 자른 모습. 플랜지 밑면이 블록에 닿는다.'),
                       (rest[2], '홈 가운데를 자른 모습. 장부가 먼저 닿으면 안 된다.')],
        'trial-stack': [(stack[0], f'가운데 머리 자리(Ø{p["values"]["TBD_so_head_D"]:g})를 인서트에 맞추고 M3×10으로 조인다.'), (stack[1], '다 조인 모습(나사 가운데를 자름).')],
    }
