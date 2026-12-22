"""The seam between the plate halves: three half-laps (front, middle, rear). In each a tab on plate L lies over a pocket in
plate R, with one M2 screw from above and a nut in the underside of R. The order-1 seam tests use the same outlines: the
L tabs on the mate coupon (tools/mate_v5.py) go into R pockets of the B coupon (tools/coupon_v5.py); the front one is
tried in three pockets (VARIANTS S1/S2/S3).

2026-12-22 (decision, docs/design.md): the middle and rear laps (LAPS) replaced the seam spine, a bar under the seam
with four M2 screws. All three laps close in one move from above, so only one of them may locate:
  - front: X and Y (0.15). Unchanged.
  - rear: a hook that only stops the halves from parting (X 0.3); free along Y (0.5).
  - middle: a plain tongue, clamped by its screw and free in the plane (0.6).
The M2 hole in the middle and rear tabs is 2.8 (the nut sits in R, so the tab moves on the screw, 0.4 each way). Their tabs
are 2.6 thick with a 1.6 head seat: the head stays 0.3 under the cover, so cover T needs no relief there.
The weak section of a lap is the tab beside the head seat (sub-model FE, 20 N on key 25 outside the case: 32 MPa with the
6.9 wide neck of the prototype), not a corner. The rear neck is therefore 9.2 wide (23 MPa) and the middle tab 9.4.

2026-11-10 (decision, docs/design.md): the v4 dovetail tab with a shallow nut pocket open to the seam face became a
straight half-lap with a locating hook and a closed press-fit nut pocket.
  - The tab drops in from above (straight walls). Its long sides locate in Y and limit in-plane rotation, the hook
    shoulder at the far end limits spreading in X; both with `fit` clearance per side. The tab end has `end_gap`.
  - The dovetail's 0.15 side clearance sat on slanted faces that could wedge; the plate is never trimmed, so a tight
    print had no fix. No switch opening lies within 5 mm of the pocket (5.72), so the tab could grow.
  - The nut sits in a hexagonal pocket closed on all sides (>= 1.0 wall to the seam face of R), deep enough to hold
    it by its flats; the floor above it keeps >= 1.0. It is pressed in (screw pull-in) and pushed out with the screw.
    A side-insert slot would need 1.0 + 1.8 + 1.0 = 3.8 of material where R has TBD_plate_T - tab_T = 2.6.
2026-11-11 (decision): the screw is a common ISO 7380 M2x5 button head (head 3.5-3.8 x 1.3) instead of the
low-head NBK SSH-M2-5 (4 x 1.1), which is hard to buy; the counterbore went 1.2 -> 1.4 so the head top stays
at Z 12.9 (0.1 under the cover) and the tab keeps MIN_WALL under the head.
2026-11-16 (decision): order 1 is held to 10 uploads. The three coupon pairs (S0 v4 dovetail control, S1, S2) became
two pieces, each with an R-type pocket end and an L-type tab end: piece 1 = S2 pocket + S1 tab, piece 2 = S1 pocket +
S2 tab. Piece 1 then piece 2 (left to right) tests S1, piece 2 then piece 1 tests S2. The S0 control was dropped: the
dovetail was replaced for its slanted faces and open pocket, and its result could not bring it back.
2026-11-21 (decision): the pockets moved to the B coupon and one standalone L tab was left; 2026-12-22 (decision) that
tab moved onto the mate coupon.

2026-12-22: the screw is M2x6 like the others (laps, bracket), so one M2 length is bought. The tip goes to Z 5.6 inside
the Front mount's nut hole (floor Z 1.5).

The numbers here are the source; the seam_* parameters of the document are documentation and are checked against
them after evaluation (build_seam_v5.check_seam). Features are fixed numbers, as for the mounts and the bracket.
"""
from dataclasses import dataclass, replace
import math

PLATE_BOTTOM_Z, PLATE_TOP_Z = 8.0, 13.0      # TBD_frame_T + TBD_standoff_H, plate_top_Z (checked after evaluation)
SPLIT_FRONT_X = 136.881                       # split_center_X + split_SO_bypass: the seam line for Y < 11
SPLIT_GAP = 0.5                               # split_plate_gap
SPLIT_LINE = [(136.881, -2.0), (136.881, 11.0), (130.881, 16.0), (130.881, 82.5), (136.881, 83.5), (136.881, 97.0)]
L_EDGE_X, R_EDGE_X = SPLIT_FRONT_X - SPLIT_GAP / 2, SPLIT_FRONT_X + SPLIT_GAP / 2
TAB_ROOT_X = 136.3                            # tab sketch starts inside plate L
POCKET_X0 = 137.0                             # pocket sketch starts in the seam gap
TAB_Y = (3.0, 10.2)                           # tab neck sides
NECK_END_X, TAB_END_X, HOOK_Y = 144.2, 147.4, 2.4   # hook: the last 3.2 mm of the tab is 2.4 wider towards +Y
PLATE_FRONT_Y = -0.367                        # -TBD_pcb0_dy + TBD_plate_gap
RABBET_INNER_Y = 1.933                        # -TBD_pcb0_dy + TBD_plate_gap + TBD_cover_wall + TBD_cover_lip_clr
COVER_LIP_H = 1.0                             # TBD_cover_lip_H
M2_CLEAR_D, M2_HEAD_D = 2.4, 4.4              # split_M2_clear_D, split_M2_head_D
SCREW_L, SCREW_HEAD_H = 6.0, 1.3              # ISO 7380 M2x6 button head (ctrl_v5.M2_L): k 1.3, dk 3.5 (max 3.8)
SCREW_HEAD_D = 3.8
NUT_AF, NUT_H = 4.0, 1.6                      # DIN 934 M2: across flats 4.0 (3.82-4.0), height 1.6
REF_NUT_AF = 3.9                              # reference nut drawn inside its tolerance so it clears a 4.0 pocket
MIN_WALL = 1.0
FRONT_PAD_HOLE_R = 2.80                       # mounts_v5: clearance in Front pad 1 for the nut bottom and screw tip
FRONT_PAD_HOLE_Z = 1.5                        # mounts_v5.PAD_ROOT_Z: floor of that hole
PLATE_REAR_Y = 94.967                         # rear edge of the plate
NUT_CORNER_R = NUT_AF / math.sqrt(3)


@dataclass(frozen=True)
class Seam:
    tab_T: float = 2.4               # tab thickness from the plate top = pocket depth
    fit: float = 0.15                # locating clearance per side (tab sides, hook shoulder)
    end_gap: float = 0.3             # tab end and hook outer faces: not locating
    screw: tuple = (140.4, 6.6)      # M2 axis
    cb_D: float = 1.4                # head counterbore in the tab (head top = PLATE_TOP_Z - cb_D + SCREW_HEAD_H)
    nut_AF: float = 4.0              # nut pocket across flats (press fit on a 4.0 nut)
    nut_D: float = 1.3               # nut pocket depth from the plate underside

    @property
    def floor(self):
        """R material under the pocket."""
        return PLATE_TOP_Z - PLATE_BOTTOM_Z - self.tab_T


PRODUCTION = Seam()
# Order-1 seam test: the L tab is the same for every variant (mate coupon, tools/mate_v5.py); the variants differ in the
# R pocket (B coupon, tools/coupon_v5.py).
VARIANTS = {
    'S1': PRODUCTION,
    'S2': replace(PRODUCTION, fit=0.25, nut_AF=4.2),
    'S3': replace(PRODUCTION, fit=0.35, nut_AF=4.4),
}


@dataclass(frozen=True)
class Lap:
    """Middle or rear lap, by its plan outlines at the plate position."""
    tab: tuple                       # starts inside plate L
    pocket: tuple                    # starts in the seam gap
    screw: tuple
    tab_T: float = 2.6
    cb_D: float = 1.6
    clear_D: float = 2.8             # M2 hole in the tab; plate R keeps M2_CLEAR_D
    head_D: float = 4.8              # head seat: the head moves with the hole
    nut_AF: float = PRODUCTION.nut_AF
    nut_D: float = PRODUCTION.nut_D


LAPS = {
    'REAR': Lap(tab=((136.3, 81.7), (144.2, 81.7), (144.2, 80.1), (147.4, 80.1), (147.4, 90.9), (136.3, 90.9)),
                pocket=((135.7, 81.2), (143.9, 81.2), (143.9, 79.6), (148.0, 79.6), (148.0, 91.4), (135.7, 91.4)),
                screw=(140.4, 86.3)),
    'MID': Lap(tab=((130.1, 34.0), (138.8, 34.0), (138.8, 43.4), (130.1, 43.4)),
               pocket=((131.0, 33.4), (139.4, 33.4), (139.4, 44.0), (131.0, 44.0)), screw=(134.9, 38.7)),
}


def outlines(seam):
    """(tab, pocket) plan polygons at the plate position."""
    (y0, y1), f, e = TAB_Y, seam.fit, seam.end_gap
    tab = [(TAB_ROOT_X, y0), (TAB_END_X, y0), (TAB_END_X, y1 + HOOK_Y), (NECK_END_X, y1 + HOOK_Y), (NECK_END_X, y1),
           (TAB_ROOT_X, y1)]
    pocket = [(POCKET_X0, y0 - f), (TAB_END_X + e, y0 - f), (TAB_END_X + e, y1 + HOOK_Y + e),
              (NECK_END_X - f, y1 + HOOK_Y + e), (NECK_END_X - f, y1 + f), (POCKET_X0, y1 + f)]
    return tab, pocket


def hexagon(x, y, across_flats):
    """Flats square to X (a vertex at 30 degrees), as the v4 pocket."""
    r = across_flats / math.sqrt(3)
    return [(x + r * math.cos(math.radians(30 + 60 * i)), y + r * math.sin(math.radians(30 + 60 * i))) for i in range(6)]


def check(seam, openings=()):
    """Walls and clearances of one variant from its numbers; raises on a production rule, returns the report.
    `openings`: shapely polygons of the 16.5 switch openings (plate position)."""
    from shapely.geometry import Point, Polygon
    tab, pocket = (Polygon(p) for p in outlines(seam))
    sx, sy = seam.screw
    head = Point(sx, sy).buffer(M2_HEAD_D / 2, quad_segs=32)
    report = dict(
        fit=seam.fit, screw=list(seam.screw),
        tab_under_head=round(seam.tab_T - seam.cb_D, 3),
        floor_under_pocket=round(seam.floor, 3),
        floor_over_nut=round(seam.floor - seam.nut_D, 3),
        nut_below_plate=round(NUT_H - seam.nut_D, 3),
        counterbore_wall=round(tab.exterior.distance(head), 3),
        nut_wall_to_seam_face=round(sx - seam.nut_AF / 2 - R_EDGE_X, 3),
        nut_pocket_minus_nut=round(seam.nut_AF - NUT_AF, 3),
        screw_tip_Z=round(PLATE_TOP_Z - seam.cb_D - SCREW_L, 3),
        nut_Z=[round(PLATE_BOTTOM_Z + seam.nut_D - NUT_H, 3), round(PLATE_BOTTOM_Z + seam.nut_D, 3)],
        pocket_to_switch_opening=round(min((pocket.distance(o) for o in openings), default=float('inf')), 3),
        tab_plan_area=round(tab.area, 2))
    assert tab.contains(head), (seam, 'counterbore leaves the tab')
    report['head_top_Z'] = round(PLATE_TOP_Z - seam.cb_D + SCREW_HEAD_H, 3)
    assert report['head_top_Z'] <= PLATE_TOP_Z - 0.1 + 1e-9 and SCREW_HEAD_D < M2_HEAD_D, (seam, report)
    assert pocket.buffer(1e-9).contains(tab.intersection(Polygon([(R_EDGE_X, -5), (200, -5), (200, 30), (R_EDGE_X, 30)]))), \
        (seam, 'tab outside its pocket')
    assert report['nut_below_plate'] >= 0 and report['nut_Z'][0] > report['screw_tip_Z'], (seam, report)   # full thread
    assert NUT_AF / math.sqrt(3) + 0.15 <= FRONT_PAD_HOLE_R, 'the nut corners do not clear the Front pad hole'
    assert report['screw_tip_Z'] - FRONT_PAD_HOLE_Z >= 1.0, (seam, 'the screw tip meets the floor of the Front pad hole')
    thin = {k: report[k] for k in ('tab_under_head', 'floor_over_nut', 'counterbore_wall', 'nut_wall_to_seam_face',
                                   'pocket_to_switch_opening') if report[k] < MIN_WALL - 1e-9}
    assert not thin, (seam, thin)
    assert HOOK_Y >= 2 * MIN_WALL and TAB_END_X - NECK_END_X >= 2 * MIN_WALL
    report['hook'] = dict(shoulder_X=NECK_END_X, depth_Y=HOOK_Y, length_X=round(TAB_END_X - NECK_END_X, 3))
    return report


def emit(feature, sketch, seam=PRODUCTION, left='PLATE_L_SPLIT_V1', right='PLATE_R_SPLIT_V1'):
    """The front lap on the plate halves (`left` the tab side, `right` the pocket side), then its reference screw and
    nut."""
    plane = lambda z: dict(type='offset', base=dict(type='origin', name='XY'), distance=str(z))
    cut = lambda distance: dict(convention='total_distance', direction='positive', distance=str(distance))
    tab, pocket = ([(round(x, 6), round(y, 6)) for x, y in poly] for poly in outlines(seam))
    sx, sy = seam.screw
    lap_Z = round(PLATE_TOP_Z - seam.tab_T, 6)

    sk = sketch('SK_SEAM_FRONT_POCKET', plane(lap_Z), [pocket])
    feature('extrude', 'SEAM_FRONT_POCKET_R', sketch=sk, profiles=dict(type='all'), extent=cut(seam.tab_T + 1),
            operation='cut', targets=[right])
    sk = sketch('SK_SEAM_FRONT_TAB', plane(lap_Z), [tab])
    feature('extrude', 'SEAM_FRONT_TAB_L', sketch=sk, profiles=dict(type='all'), extent=cut(seam.tab_T),
            operation='join', targets=[left])
    feature('cylinder', 'SEAM_FRONT_M2_CLEAR', axis=[0.0, 0.0, 1.0], base=[sx, sy, PLATE_BOTTOM_Z - 1],
            height=str(PLATE_TOP_Z - PLATE_BOTTOM_Z + 2), radius=str(M2_CLEAR_D / 2), operation='cut',
            participants=[left, right])
    feature('cylinder', 'SEAM_FRONT_M2_HEAD', axis=[0.0, 0.0, 1.0], base=[sx, sy, round(PLATE_TOP_Z - seam.cb_D, 6)],
            height='2', radius=str(M2_HEAD_D / 2), operation='cut', participants=[left])
    sk = sketch('SK_SEAM_FRONT_NUT', plane(PLATE_BOTTOM_Z - 0.5), [hexagon(sx, sy, seam.nut_AF)])
    feature('extrude', 'SEAM_FRONT_NUT_POCKET_R', sketch=sk, profiles=dict(type='all'), extent=cut(0.5 + seam.nut_D),
            operation='cut', targets=[right])
    # The strip between the cover lip rabbet and the pocket would be a 0.9 mm fin above the rabbet floor: remove it.
    front = min(y for _, y in pocket)
    end = max(x for x, _ in pocket)
    feature('box', 'SEAM_FRONT_RABBET_MERGE_R', corner=[POCKET_X0, 1.7, PLATE_TOP_Z - COVER_LIP_H],
            length=str(round(end - POCKET_X0, 6)), width=str(round(front + 0.75 - 1.7, 6)), height=str(COVER_LIP_H + 0.5),
            operation='cut', participants=[right])
    emit_fastener(feature, sketch, 'REF_M2_SEAM_FRONT', seam.screw, seam.cb_D, seam.nut_D)


def emit_fastener(feature, sketch, name, at, cb_D, nut_D):
    """Reference M2x6 button head on its seat and the nut pressed into the pocket: bodies `name` and `name`_NUT."""
    x, y = at
    seat, nut, nut_Z = round(PLATE_TOP_Z - cb_D, 6), f'{name}_NUT', round(PLATE_BOTTOM_Z + nut_D - NUT_H, 6)
    feature('cylinder', name, axis=[0.0, 0.0, 1.0], base=[x, y, round(seat - SCREW_L, 6)], body_names=[name],
            height=str(SCREW_L), operation='new_body', radius='(2 mm) / 2')
    feature('cylinder', f'{name}_HEAD_JOIN', axis=[0.0, 0.0, 1.0], base=[x, y, seat], height=str(SCREW_HEAD_H),
            operation='join', participants=[name], radius=f'({SCREW_HEAD_D:g} mm) / 2')
    sk = sketch(f'{nut}_SK', dict(type='offset', base=dict(type='origin', name='XY'), distance=str(nut_Z)),
                [hexagon(x, y, REF_NUT_AF)])
    feature('extrude', f'{nut}_HEX', sketch=sk, profiles=dict(type='all'), operation='new_body', body_names=[nut],
            extent=dict(convention='total_distance', direction='positive', distance=str(NUT_H)))
    feature('cylinder', f'{nut}_THREAD_VOID', axis=[0.0, 0.0, 1.0], base=[x, y, round(nut_Z - 0.2, 6)], height='2',
            operation='cut', participants=[nut], radius='(2 mm) / 2')


def plate_r_plan():
    """Plate R's side of the seam line, without openings (for the plan checks)."""
    from shapely.geometry import LineString, Polygon
    right = Polygon([*SPLIT_LINE, (300, 97.0), (300, -2.0)])
    return right.difference(LineString(SPLIT_LINE).buffer(SPLIT_GAP / 2, cap_style='flat', join_style='mitre'))


def check_lap(lap, openings=(), under=()):
    """Walls and clearances of a middle or rear lap in plan; raises on a production rule, returns the report.
    `openings`: the 16.5 switch openings; `under`: plan shapes at plate height below R (the mount tops) the nut must
    clear."""
    from shapely.geometry import Point, Polygon
    tab, pocket, at = Polygon(lap.tab), Polygon(lap.pocket), Point(lap.screw)
    over_r = tab.intersection(plate_r_plan())
    others = [Polygon(outlines(PRODUCTION)[1]), *(Polygon(o.pocket) for o in LAPS.values() if o is not lap)]
    floor = PLATE_TOP_Z - PLATE_BOTTOM_Z - lap.tab_T
    seat = PLATE_TOP_Z - lap.cb_D
    report = dict(
        screw=list(lap.screw), tab_plan_area=round(tab.area, 2),
        play=round(min(over_r.distance(e) for e in [plate_r_plan().difference(pocket)]), 3),
        screw_play=round((lap.clear_D - 2.0) / 2, 3),
        tab_under_head=round(lap.tab_T - lap.cb_D, 3), floor_under_pocket=round(floor, 3),
        floor_over_nut=round(floor - lap.nut_D, 3),
        counterbore_wall=round(tab.exterior.distance(at) - lap.head_D / 2, 3),
        pocket_to_switch_opening=round(min((pocket.distance(o) for o in openings), default=float('inf')), 3),
        pocket_to_rear_rabbet=round(PLATE_REAR_Y - (RABBET_INNER_Y - PLATE_FRONT_Y) - pocket.bounds[3], 3),
        nut_to_mount=round(min((at.distance(u) for u in under), default=float('inf')) - NUT_CORNER_R, 3),
        head_top_Z=round(seat + SCREW_HEAD_H, 3), screw_tip_Z=round(seat - SCREW_L, 3),
        nut_Z=[round(PLATE_BOTTOM_Z + lap.nut_D - NUT_H, 3), round(PLATE_BOTTOM_Z + lap.nut_D, 3)])
    walls = ('tab_under_head', 'floor_over_nut', 'counterbore_wall', 'pocket_to_switch_opening', 'pocket_to_rear_rabbet')
    thin = {k: report[k] for k in walls if report[k] < MIN_WALL - 1e-9}
    assert not thin, (lap, thin)
    assert pocket.contains(over_r) and all(pocket.distance(o) > MIN_WALL for o in others), (lap, 'tab or pocket')
    assert report['play'] >= 0.3 - 1e-6 and report['screw_play'] >= 0.4 - 1e-9, (lap, report)      # the front lap locates
    assert (lap.head_D - SCREW_HEAD_D) / 2 >= report['screw_play'], (lap, 'the head binds before the shank')
    assert report['head_top_Z'] <= PLATE_TOP_Z - 0.3 + 1e-9, (lap, report)                         # no relief in the cover
    assert report['nut_Z'][0] > report['screw_tip_Z'] and report['nut_to_mount'] >= 0.3, (lap, report)
    return report


def emit_laps(feature, sketch, left='PLATE_L_SPLIT_V1', right='PLATE_R_SPLIT_V1'):
    """The middle and rear laps on the plate halves, then their reference screws and nuts."""
    plane = lambda z: dict(type='offset', base=dict(type='origin', name='XY'), distance=str(round(z, 6)))
    up = lambda distance: dict(convention='total_distance', direction='positive', distance=str(round(distance, 6)))
    whole, axis = dict(type='all'), [0.0, 0.0, 1.0]
    for name, lap in LAPS.items():
        (x, y), lap_Z, seat = lap.screw, PLATE_TOP_Z - lap.tab_T, round(PLATE_TOP_Z - lap.cb_D, 6)
        sk = sketch(f'SK_SEAM_{name}_POCKET', plane(lap_Z), [list(lap.pocket)])
        feature('extrude', f'SEAM_{name}_POCKET_R', sketch=sk, profiles=whole, extent=up(lap.tab_T + 1), operation='cut',
                targets=[right])
        sk = sketch(f'SK_SEAM_{name}_TAB', plane(lap_Z), [list(lap.tab)])
        feature('extrude', f'SEAM_{name}_TAB_L', sketch=sk, profiles=whole, extent=up(lap.tab_T), operation='join',
                targets=[left])
        for body, d in ((left, lap.clear_D), (right, M2_CLEAR_D)):
            feature('cylinder', f'SEAM_{name}_M2_CLEAR_{body[6]}', axis=axis, base=[x, y, PLATE_BOTTOM_Z - 1],
                    height=str(PLATE_TOP_Z - PLATE_BOTTOM_Z + 2), radius=str(d / 2), operation='cut', participants=[body])
        feature('cylinder', f'SEAM_{name}_M2_HEAD', axis=axis, base=[x, y, seat], height='3', radius=str(lap.head_D / 2),
                operation='cut', participants=[left])
        sk = sketch(f'SK_SEAM_{name}_NUT', plane(PLATE_BOTTOM_Z - 0.5), [hexagon(x, y, lap.nut_AF)])
        feature('extrude', f'SEAM_{name}_NUT_POCKET_R', sketch=sk, profiles=whole, extent=up(0.5 + lap.nut_D),
                operation='cut', targets=[right])
        emit_fastener(feature, sketch, f'REF_M2_SEAM_{name}', lap.screw, lap.cb_D, lap.nut_D)
