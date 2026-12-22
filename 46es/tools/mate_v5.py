"""The order-1 mate coupon: everything that meets the plate from below or from the side, in one MJF part. It keeps the
body and file name of the snap trial it grew from (CTRL_SNAP_TRIAL, ctrl_snap_trial).

2026-12-22 (decision, docs/design.md): the snap trial, the standalone seam L tab and the SO insert bosses of the B
coupon became one part, and the rear rest joint was added. The B coupon (tools/coupon_v5.py) keeps what is cut into the
plate, this part what meets it, the boss tab what the cover has. Three zones along Y, joined by webs, and a rail:

  plate end (-Y)   a strip of plate L's front edge: seam tab, SO6 counterbore, leg magnet pocket and lip rabbet at their
                   real distances. It hooks into the R pockets S1/S2/S3 of the B coupon and carries the boss tab. Its
                   top is flush with the bracket's screw pads, so the whole part prints top face down like plate and
                   bracket.
  snap seats       ctrl_v5.trial_seats(): bracket seats A, B, C, unchanged.
  mount end (+Y)   the four SO insert bosses (4.0/4.2/4.4/4.6, the 4.2 one clipped to SO4's wall) on a 3 mm mount
                   frame, and one rear rest block. It is drawn upside down (mount underside at Z 8), so it prints
                   mount-underside down, as the mounts and the rest blocks do. The B coupon is held against the Z 0 side.
  seam rail (+X)   2026-12-22 (decision): the seam edge of plate L with all three tabs - front, middle, rear - at
                   their real distances along the seam, on the far ends of the snap seats. It goes into the pockets S1,
                   MID and REAR of the B coupon in one move, as the plate halves close. The seam's 6 mm bend is left
                   out: both edges are straight and the middle lap is moved out by it.

One description (PRISMS) gives the features, the expected volume and the shapes of the stack checks in coupon_v5.
Numbers are fixed, as in seam_v5 and ctrl_v5; check() compares them with the evaluated parameters.
"""
import math

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import ctrl_v5
import mounts_v5
import seam_v5

BODY = ctrl_v5.TRIAL_BODY
PLATE_END, MOUNT_END, RAIL = f'{BODY}_PLATE_END', f'{BODY}_MOUNT_END', f'{BODY}_RAIL'      # joined into BODY by the last combine
COLOR = [143, 191, 106]
TOP_Z = ctrl_v5.PLATE_BOTTOM               # 8.0: screw pads, plate-end top and mount-end underside
WEB = 3.0                                  # web length between a zone and the seat rail
WEB_X = (113.9, 124.5)                     # inside the rails' X span 113..125
FUSE = ctrl_v5.FUSE

# --- plate end: plate L coordinates (px, py) -> this part ------------------------------------------------------
PLATE_FRONT_Y = seam_v5.PLATE_FRONT_Y
STRIP_X0, STRIP_Y1 = 111.0, 16.0           # strip of plate L: back face X, rear edge Y (past the seam bend at Y 11)
SO6 = mounts_v5.SO_ANCHORS['SO6'][1]
CB_D, CB_DEPTH, BORE_D = 6.6, 3.5, 3.8     # TBD_so_head_D, TBD_so_cb_D, TBD_so_screw_D + TBD_so_clr
LEGMAG_DX = -15.0                          # leg magnet beside SO6: near enough for the boss tab to cover both
LEGMAG_AT = (round(SO6[0] + LEGMAG_DX, 6), 2.5)       # v5_legmag_*_Y: the real distance from the plate edge
LEGMAG_D, LEGMAG_DEPTH = 3.3, 2.1          # TBD_magnet_D + 2 v5_legmag_plate_clr, TBD_magnet_T + TBD_magnet_clr
LEGPAD_HALF = 4.0                          # v5_legpad_L / 2: the rabbet starts here
Z_SHIFT = TOP_Z - seam_v5.PLATE_TOP_Z      # plate Z -> part Z (-5)
SEAT_A, SEAT_C = ctrl_v5.trial_seats()[0], ctrl_v5.trial_seats()[-1]
RAIL_FRONT = round(ctrl_v5.PCB_Y + SEAT_C[2][1] - ctrl_v5.reach(SEAT_C[1]['stop_gap']), 6)
RAIL_REAR = round(ctrl_v5.PCB_Y + ctrl_v5.PCB_W + SEAT_A[2][1] + ctrl_v5.reach(SEAT_A[1]['stop_gap']), 6)
STRIP_AT = (113.4, RAIL_FRONT - WEB)       # part position of plate (STRIP_X0, PLATE_FRONT_Y)

# --- mount end -------------------------------------------------------------------------------------------------
FRAME_T, BOSS_H = 3.0, 5.0                 # TBD_frame_T; boss Z 3..8 on the mounts
INSERT_D = (4.0, 4.2, 4.4, 4.6)            # the second is mounts_v5.INSERT_HOLE_D
INSERT_X, INSERT_PITCH = 117.5, 9.0
INSERT_DEPTH = 5.0                         # v5_so_insert_hole_depth
BOSS_GAP = 1.0                             # boss to the web: the boss stands free, as Ø8 on the frame
INSERT_Y = round(RAIL_REAR + WEB + BOSS_GAP + mounts_v5.BOSS_D / 2, 6)
SO4_WALL, SO4_INDEX = 1.56, 1              # mount SO4's clipped wall, on the nominal hole
FRAME_BOX = (113.2, RAIL_REAR + WEB - 0.2, 148.8, round(INSERT_Y + mounts_v5.BOSS_D / 2 + 0.5, 6))
FRAME_CHAMFER = 3.0                        # corner beside the 4.0 hole
REST_X, REST_GAP = 131.0, 1.0              # rest block centre; its wall-side face to the frame edge
# v5_rear_rest_*; fit and fit_Z are the notch clearances (B coupon)
REST = dict(L=14.0, W=4.0, H=4.5, lip_W=1.75, lip_H=2.5, tenon_L=6.0, tenon_H=1.3, gap=0.5, fit=0.25, fit_Z=0.4)
REST_LINK = (12.0, 0.7, 2.8)               # width, Z from the mount underside: stays under the plate flange (Z 5)
# --- seam rail: plate L coordinates (px, py) -> this part, moved only -------------------------------------------------
RAIL_W, RAIL_MARGIN = 6.0, 2.0             # rail behind the seam face; its ends past the front and rear tabs
RAIL_X0 = round(ctrl_v5.PCB_X + ctrl_v5.PCB_L + ctrl_v5.CLR + 0.5, 6)          # inside the seats' end walls (1.5 thick)
RAIL_FACE_X = round(ctrl_v5.PCB_X + ctrl_v5.PCB_L + ctrl_v5.CLR + ctrl_v5.WALL + RAIL_W, 6)       # = seam_v5.L_EDGE_X
MID_DX = round(seam_v5.L_EDGE_X - (seam_v5.SPLIT_LINE[2][0] - seam_v5.SPLIT_GAP / 2), 6)     # the bend of the seam
RAIL_AT_Y = round(FRAME_BOX[1] - 1.0 - RAIL_MARGIN - max(y for _, y in seam_v5.LAPS['REAR'].tab), 6)     # part Y of plate Y 0
SEAT_DOTS = {'A': 0, 'B': 1, 'C': 2}       # marks on the roof over the screw block
DOT_D, DOT_DEPTH = 1.5, 0.5
DOT_X, DOT_DY = (120.4, 123.0), -7.6       # beside the screw pads, over the solid screw block


def from_plate(px, py):
    """Plate L plan coordinates to this part: -90 degrees, plate +X (across the seam) points to -Y."""
    return round(STRIP_AT[0] + py - PLATE_FRONT_Y, 6), round(STRIP_AT[1] - (px - STRIP_X0), 6)


def on_rail(px, py):
    """Plate L plan coordinates to the seam rail (the front and rear laps; the middle one is moved by MID_DX first)."""
    return round(RAIL_FACE_X + px - seam_v5.L_EDGE_X, 6), round(RAIL_AT_Y + py, 6)


def rail_laps():
    """[(name, tab outline, screw, tab_T, M2 hole, head D, head depth)] at plate positions with a straight seam."""
    front = seam_v5.PRODUCTION
    out = [('FRONT', seam_v5.outlines(front)[0], front.screw, front.tab_T, seam_v5.M2_CLEAR_D, seam_v5.M2_HEAD_D, front.cb_D)]
    for name, lap in seam_v5.LAPS.items():
        dx = MID_DX if name == 'MID' else 0.0
        out.append((name, [(x + dx, y) for x, y in lap.tab], (lap.screw[0] + dx, lap.screw[1]), lap.tab_T, lap.clear_D,
                    lap.head_D, lap.cb_D))
    return out


def rail_box():
    y = [p[1] for _, tab, *_ in rail_laps() for p in tab]
    return box(RAIL_X0, on_rail(0, min(y) - RAIL_MARGIN)[1], RAIL_FACE_X, on_rail(0, max(y) + RAIL_MARGIN)[1])


def turned(points):
    return Polygon([from_plate(x, y) for x, y in points])


def circle(x, y, d):
    return Point(x, y).buffer(d / 2, quad_segs=256)


def strip():
    """Plan of the plate L strip in plate coordinates, cut along the seam line."""
    gap = LineString(seam_v5.SPLIT_LINE).buffer(seam_v5.SPLIT_GAP / 2, cap_style='flat', join_style='mitre')
    return min(box(STRIP_X0, PLATE_FRONT_Y, 154.0, STRIP_Y1).difference(gap).geoms, key=lambda g: g.bounds[0])


def prisms():
    """[(body, name, 'add' | 'cut', shape or (x, y, diameter), z0, z1)] of both ends, in feature order. A cut reaches
    past the faces it opens; volumes come from the slabs of the result."""
    seam, (sx, sy) = seam_v5.PRODUCTION, seam_v5.PRODUCTION.screw
    tab, _ = seam_v5.outlines(seam)
    bottom, over = seam_v5.PLATE_BOTTOM_Z + Z_SHIFT, 1.0
    (fx0, fy0, fx1, fy1), c = FRAME_BOX, FRAME_CHAMFER
    out = [
        (PLATE_END, 'STRIP', 'add', turned(strip().exterior.coords[:-1]), bottom, TOP_Z),
        (PLATE_END, 'RABBET', 'cut', turned(box(LEGMAG_AT[0] + LEGPAD_HALF, PLATE_FRONT_Y - 1, 140.0, seam_v5.RABBET_INNER_Y)
                                            .exterior.coords[:-1]), TOP_Z - seam_v5.COVER_LIP_H, TOP_Z + over),
        (PLATE_END, 'TAB', 'add', turned(tab), TOP_Z - seam.tab_T, TOP_Z),
        (PLATE_END, 'M2_CLEAR', 'cut', (*from_plate(sx, sy), seam_v5.M2_CLEAR_D), bottom - over, TOP_Z + over),
        (PLATE_END, 'M2_HEAD', 'cut', (*from_plate(sx, sy), seam_v5.M2_HEAD_D), TOP_Z - seam.cb_D, TOP_Z + over),
        (PLATE_END, 'SO6_BORE', 'cut', (*from_plate(*SO6), BORE_D), bottom - over, TOP_Z + over),
        (PLATE_END, 'SO6_CB', 'cut', (*from_plate(*SO6), CB_D), TOP_Z - CB_DEPTH, TOP_Z + over),
        (PLATE_END, 'LEGMAG', 'cut', (*from_plate(*LEGMAG_AT), LEGMAG_D), TOP_Z - LEGMAG_DEPTH, TOP_Z + over),
        # web: inside the strip (Z 3..8) and the front rail (Z 1..7.7)
        (PLATE_END, 'WEB', 'add', box(WEB_X[0], RAIL_FRONT - WEB - FUSE, WEB_X[1], RAIL_FRONT + FUSE), bottom + 0.5, 7.2),
        (MOUNT_END, 'FRAME', 'add', Polygon([(fx0, fy0), (fx1, fy0), (fx1, fy1), (fx0 + c, fy1), (fx0, fy1 - c)]),
         TOP_Z - FRAME_T, TOP_Z),
        # web: up the rear rail's face (Z 1..4.9) to the frame
        (MOUNT_END, 'WEB', 'add', box(WEB_X[0], RAIL_REAR - FUSE, WEB_X[1], RAIL_REAR + WEB), 1.5, TOP_Z - 0.5),
    ]
    out.append((RAIL, 'BAR', 'add', rail_box(), bottom, TOP_Z))
    for name, tab_xy, at, tab_T, clear_D, head_D, cb_D in rail_laps():
        out += [(RAIL, f'{name}_TAB', 'add', Polygon([on_rail(*q) for q in tab_xy]), TOP_Z - tab_T, TOP_Z),
                (RAIL, f'{name}_M2_CLEAR', 'cut', (*on_rail(*at), clear_D), bottom - over, TOP_Z + over),
                (RAIL, f'{name}_M2_HEAD', 'cut', (*on_rail(*at), head_D), TOP_Z - cb_D, TOP_Z + over)]
    for i in range(len(INSERT_D)):
        out.append((MOUNT_END, f'BOSS_{i}', 'add', (insert_x(i), INSERT_Y, mounts_v5.BOSS_D), 0.0, TOP_Z - FRAME_T + 0.5))
    clip = INSERT_Y + mounts_v5.INSERT_HOLE_D / 2 + SO4_WALL
    out.append((MOUNT_END, 'BOSS_SO4_CLIP', 'cut', box(insert_x(SO4_INDEX) - 5, clip, insert_x(SO4_INDEX) + 5, clip + 2),
                -over, TOP_Z - FRAME_T))
    for i, d in enumerate(INSERT_D):
        out.append((MOUNT_END, f'INSERT_{i}', 'cut', (insert_x(i), INSERT_Y, d), -over, INSERT_DEPTH))
        out.append((MOUNT_END, f'INSERT_BORE_{i}', 'cut', (insert_x(i), INSERT_Y, mounts_v5.SO_BORE_D), -over, TOP_Z + over))
    r, y0 = REST, rest_face()
    up = lambda z: TOP_Z - z                     # assembly Z -> part Z on this end
    seat = r['gap'] + r['H']
    half, (link_w, link_z0, link_z1) = r['L'] / 2, REST_LINK
    out += [
        (MOUNT_END, 'REST', 'add', box(REST_X - half, y0, REST_X + half, y0 + r['W']), up(seat), up(r['gap'])),
        (MOUNT_END, 'REST_LIP', 'add', box(REST_X - half, y0 + r['W'] - r['lip_W'], REST_X + half, y0 + r['W']),
         up(seat + r['lip_H']), up(seat - 0.05)),
        (MOUNT_END, 'REST_TENON', 'add', box(REST_X - r['tenon_L'] / 2, y0, REST_X + r['tenon_L'] / 2,
                                             y0 + r['W'] - r['lip_W'] + 0.05), up(seat + r['tenon_H']), up(seat - 0.05)),
        (MOUNT_END, 'REST_LINK', 'add', box(REST_X - link_w / 2, FRAME_BOX[3] - FUSE, REST_X + link_w / 2, y0 + FUSE),
         up(link_z1), up(link_z0)),
    ]
    return out


def insert_x(i):
    return INSERT_X + INSERT_PITCH * i


def rest_face():
    """Y of the rest block's wall-side face, flush with the plate edge in use; the plate lies towards +Y."""
    return round(FRAME_BOX[3] + REST_GAP, 6)


def dots():
    """Seat marks: (x, y) of each dot, in the roof top."""
    f = ctrl_v5.frame()
    return [(DOT_X[k] + dx, round(f['yc'] + dy + DOT_DY, 6)) for seat, _, (dx, dy) in ctrl_v5.trial_seats()
            for k in range(SEAT_DOTS[seat])]


def plan(shape):
    return circle(*shape) if isinstance(shape, tuple) else shape


def slab_volume(items):
    """Volume of [(add | cut, shape, z0, z1)] applied in order, from horizontal slabs."""
    items = [(op, plan(shape), z0, z1) for op, shape, z0, z1 in items]
    zs = sorted({z for _, _, a, b in items for z in (a, b)})
    volume = 0.0
    for a, b in zip(zs, zs[1:]):
        section = Polygon()
        for op, shape, z0, z1 in items:
            if z0 < (a + b) / 2 < z1:
                section = section.union(shape) if op == 'add' else section.difference(shape)
        volume += section.area * (b - a)
    return volume


def items():
    """The whole part as [(add | cut, shape, z0, z1)] in feature order; the seats' lips as their boxes."""
    out = [p[2:] for p in prisms()]
    z0, z1 = ctrl_v5.trial_bridge_z()
    out += [('add', box(*bridge), z0, z1) for bridge in ctrl_v5.trial_bridges()]
    for _, spec, offset in ctrl_v5.trial_seats():
        seat = ctrl_v5.bracket(**spec, offset=offset)
        for p in seat['prisms']:
            shape = unary_union([circle(*c, 2 * r) for c, r in p['circles']]) if p['circles'] else p['shape']
            out.append(('add', shape, p['z0'], p['z1']))
        out += [('add', box(b[0], b[1], b[2], b[3]), b[4], b[5]) for b in (lip['bbox'] for lip in seat['lips'])]
        z0, z1 = seat['cuts']['nut_z']
        out += [('cut', nut, z0, z1) for nut in seat['cuts']['nut']]
        out += [('cut', (x, y, ctrl_v5.M2_CLEAR_D), z1, TOP_Z) for x, y in seat['cuts']['screws']]
    return out + [('cut', (x, y, DOT_D), ctrl_v5.ROOF_TOP - DOT_DEPTH, ctrl_v5.ROOF_TOP) for x, y in dots()]


def bounds():
    """Expected bounding box (x0, y0, z0, x1, y1, z1)."""
    seats = [ctrl_v5.SHOULDER_X0, ctrl_v5.PCB_X + ctrl_v5.PCB_L + ctrl_v5.CLR + ctrl_v5.WALL]
    end = max([seats[1], *(on_rail(x, 0)[0] for _, tab, *_ in rail_laps() for x, _ in tab)])
    return (seats[0], from_plate(seam_v5.TAB_END_X, 0)[1], 0.0, end, round(rest_face() + REST['W'], 6), TOP_Z)


def rail_in_seats():
    """Volume the seam rail shares with the outer end walls of the seats."""
    shapes = [(p['shape'].intersection(rail_box()), p['z0'], p['z1']) for _, spec, offset in ctrl_v5.trial_seats()
              for p in ctrl_v5.bracket(**spec, offset=offset)['prisms'] if not p['circles']]
    bottom = seam_v5.PLATE_BOTTOM_Z + Z_SHIFT
    zs = sorted({bottom, TOP_Z, *(z for _, a, b in shapes for z in (a, b) if bottom < z < TOP_Z)})
    return sum(unary_union([s for s, z0, z1 in shapes if z0 < (a + b) / 2 < z1]).area * (b - a) for a, b in zip(zs, zs[1:]))


def expected_volume():
    """The two ends and the seam rail exactly, outside the seats, plus ctrl_v5's estimate of the seats."""
    ends = sum(slab_volume([p[2:] for p in prisms() if p[0] == body]) for body in (PLATE_END, MOUNT_END, RAIL))
    front, rear = (next(p for p in prisms() if p[:2] == (body, 'WEB')) for body in (PLATE_END, MOUNT_END))
    width = WEB_X[1] - WEB_X[0]
    inside_rails = width * FUSE * (front[5] - front[4]) + width * FUSE * (ctrl_v5.UNDER_SWITCH_Z - rear[4])
    return ends - inside_rails - rail_in_seats() + ctrl_v5.trial_volume() - len(dots()) * math.pi * DOT_D ** 2 / 4 * DOT_DEPTH


def emit(feature, sketch, doc):
    """Both ends and the seam rail as their own bodies, then the snap seats, combined into BODY; the seat marks last."""
    plane = lambda z: dict(type='offset', base=dict(type='origin', name='XY'), distance=str(round(z, 6)))
    started = set()
    for body, name, op, shape, z0, z1 in prisms():
        operation = ('join' if op == 'add' else 'cut') if body in started else 'new_body'
        height = str(round(z1 - z0, 6))
        if isinstance(shape, tuple):
            x, y, d = shape
            feature('cylinder', f'{body}_{name}', axis=[0.0, 0.0, 1.0], base=[x, y, round(z0, 6)], height=height,
                    radius=str(d / 2), operation=operation, participants=[body])
        else:
            sk = sketch(f'SK_{body}_{name}', plane(z0), [[(round(x, 6), round(y, 6)) for x, y in shape.exterior.coords[:-1]]])
            feature('extrude', f'{body}_{name}', sketch=sk, profiles=dict(type='all'), operation=operation,
                    extent=dict(convention='total_distance', direction='positive', distance=height),
                    **(dict(targets=[body]) if body in started else dict(body_names=[body])))
        started.add(body)
    ctrl_v5.emit_trial(feature, sketch, tools=(PLATE_END, MOUNT_END, RAIL))
    doc['appearances']['bodies'][BODY] = dict(name='Custom', color=COLOR, opacity=1.0)
    for i, (x, y) in enumerate(dots(), 1):
        feature('cylinder', f'{BODY}_DOT_{i}', axis=[0.0, 0.0, 1.0], base=[x, y, ctrl_v5.ROOF_TOP - DOT_DEPTH],
                height=str(DOT_DEPTH + 0.5), radius=str(DOT_D / 2), operation='cut', participants=[BODY])


def check(evaluated, values):
    """The part is one closed body of the expected size and volume; its numbers are the production parameters."""
    r = REST
    for name, value in [('TBD_so_head_D', CB_D), ('TBD_so_cb_D', CB_DEPTH), ('TBD_magnet_D', LEGMAG_D - 2 * values['v5_legmag_plate_clr']),
                        ('v5_legmag_L_Y', LEGMAG_AT[1]), ('v5_legpad_L', 2 * LEGPAD_HALF), ('TBD_frame_T', FRAME_T),
                        ('v5_so_insert_hole_D', INSERT_D[SO4_INDEX]), ('v5_so_insert_hole_depth', INSERT_DEPTH),
                        ('v5_so_bore_D', mounts_v5.SO_BORE_D),
                        ('v5_so_boss_D', mounts_v5.BOSS_D), ('v5_rear_rest_L', r['L']), ('v5_rear_rest_W', r['W']),
                        ('v5_rear_rest_H', r['H']), ('v5_rear_rest_lip_W', r['lip_W']), ('v5_rear_rest_lip_H', r['lip_H']),
                        ('v5_rear_rest_tenon_L', r['tenon_L']), ('v5_rear_rest_tenon_H', r['tenon_H']),
                        ('v5_rear_rest_gap', r['gap']), ('v5_rear_rest_fit', r['fit']), ('v5_rear_rest_fit_Z', r['fit_Z'])]:
        assert abs(values[name] - value) < 1e-9, (name, values[name], value)
    assert abs(values['TBD_so_screw_D'] + values['TBD_so_clr'] - BORE_D) < 1e-9
    assert abs(values['TBD_magnet_T'] + values['TBD_magnet_clr'] - LEGMAG_DEPTH) < 1e-9
    assert abs(FRAME_T + BOSS_H - TOP_Z) < 1e-9 and abs(BOSS_H - INSERT_DEPTH) < 1e-9
    b = next(b for b in evaluated['bodies'] if b['name'] == BODY)
    got, box_ = tuple(b['bbox']['min']) + tuple(b['bbox']['max']), bounds()
    assert b['closed'] and all(abs(g - e) < 1e-3 for g, e in zip(got, box_)), (got, box_)
    volume = expected_volume()
    assert abs(b['volume_mm3'] - volume) / volume < 0.01, (b['volume_mm3'], volume)
    return dict(volume_mm3=round(b['volume_mm3'], 3), estimate_mm3=round(volume, 3),
                size=[round(box_[k + 3] - box_[k], 3) for k in range(3)], insert_holes=list(INSERT_D))
