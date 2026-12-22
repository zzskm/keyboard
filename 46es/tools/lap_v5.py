"""Prototype: the plate halves joined by three half-laps instead of the seam spine (user option, 2026-12-22).

  python 46es/tools/lap_v5.py     .cache/v5/lap_v5.sc and lap_v5.json; the production CAD is only read

Not production: build_seam_v5.py still builds the spine. This script takes the document of the current production CAD,
removes the spine (body, plate seats, four M2 and nuts) and the Rear mount, and appends
- a rear lap at the SO3 end: the tab of plate L lies over plate R like the front seam (tools/seam_v5.py). Its hook only
  stops the halves from parting (X); it is free along Y;
- a middle lap between keys 1/23 and 2/24: a plain tongue, clamped by its screw and free in the plane;
- a full-height Rear mount whose top carries both halves along the seam, with channels for the three row wires and an open
  pocket over the H02 case screw.
The front seam alone locates the halves (0.15); the rear lap adds the rotation (0.3 in X); the middle lap locates
nothing. Rear and middle head seats are 1.6 deep, so the heads stay 0.3 under the cover and cover T is unchanged.

Checked 2026-12-22: no overlaps with any other body; 5 N on a key in the case deflects no more than with the spine. Outside
the case the seam is stiffer when the module is held or twisted, but weaker when pressed at its middle (10 N: step 0.26
against 0.05 mm), so the seam needs a support under it while switches go in.
"""
import json
import zipfile

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import build_seam_v5 as B
import hardware_v5
import mounts_v5
import seam_v5
from common import write_json

L, R, REAR = 'PLATE_L_SPLIT_V1', 'PLATE_R_SPLIT_V1', mounts_v5.MOUNTS['REAR']
TAB_T, CB_D, NUT_AF, NUT_D = 2.6, 1.6, seam_v5.PRODUCTION.nut_AF, seam_v5.PRODUCTION.nut_D
TAB_CLEAR_D, HEAD_D = 2.8, 4.8       # the tab moves on the screw (the nut sits in R): 0.4 each way, and the head with it
MID_L_EDGE, MID_R_EDGE = 130.631, 131.131
# name: (tab, pocket, screw). Front seam vocabulary: neck, then a hook at the tab end
LAPS = {
    'REAR': ([(136.3, 84.0), (144.2, 84.0), (144.2, 81.6), (147.4, 81.6), (147.4, 90.9), (136.3, 90.9)],
             [(137.0, 83.5), (143.9, 83.5), (143.9, 81.1), (148.0, 81.1), (148.0, 91.4), (137.0, 91.4)], (140.4, 87.45)),
    'MID': ([(130.1, 36.0), (138.8, 36.0), (138.8, 43.4), (130.1, 43.4)],
            [(131.0, 35.4), (139.4, 35.4), (139.4, 44.0), (131.0, 44.0)], (134.9, 39.7)),
}
# Rear mount: full height under the seam, except the row-wire channels (the spine's groove positions) and H02
WIRE_Y, WIRE_W = (49.0, 64.0, 72.0), 4.0
H02_POCKET_W = 6.0
SO3_KEEP_Y = 82.5                    # behind this line the drawing's SO3 pad stays as it is
REMOVED = ('PLATE_SPINE_', 'SPINE_', 'SK_SPINE_', 'MOUNT_REAR_', 'SK_MOUNT_REAR_', 'PLATE_SO3_SEAT_RESTORE',
           'PLATE_SO3_BORE_REOPEN', *(f'REF_M2_PLATE_{i}' for i in (3, 4, 5, 6)))


def openings():
    return unary_union([Polygon(p) for p in B.switch_openings()])


def rear_profile():
    """The Rear mount of the drawing with its pads grown to the whole outline."""
    drawing = mounts_v5.read_drawing()
    outline = drawing['outlines']['REAR']
    (hx, hy), half = mounts_v5.CASE_ANCHORS['H02'][1], mounts_v5.CASE_ANCHORS['H02'][3]
    cuts = [box(110, y - WIRE_W / 2, 150, y + WIRE_W / 2) for y in WIRE_Y]
    cuts.append(LineString([(hx, hy - half), (hx, hy + half)]).buffer(H02_POCKET_W / 2))
    cuts.append(box(110, 30, 150, LAPS['MID'][2][1] + 2.31 + 0.6))          # nut of the middle lap, 0.3 below plate R
    front = outline.intersection(box(110, 30, 150, SO3_KEEP_Y)).difference(unary_union(cuts)).difference(
        openings().buffer(0.3, join_style='mitre'))
    front = front.buffer(-mounts_v5.MIN_WALL).buffer(mounts_v5.MIN_WALL, join_style='mitre').intersection(front)
    so3 = max(drawing['pads']['REAR'], key=lambda p: p.centroid.y)
    pads = unary_union([front, so3, outline.intersection(box(110, 80, 150, 88)).difference(openings().buffer(0.3))])
    drawing['pads']['REAR'] = [p for p in mounts_v5.parts(pads.simplify(0.005)) if p.area > 8]
    profile = mounts_v5.profiles(drawing)['REAR']
    # A pad that stands free is an island in its pocket: the sketch wants plain outlines, so the pocket is cut in two there
    x = mounts_v5.SO_ANCHORS['SO3'][1][0]
    halves = [box(100, 30, x + 0.02, 100), box(x - 0.02, 30, 160, 100)]
    profile['step_pockets'] = [q for p in profile['step_pockets']
                               for q in ([s for h in halves for s in mounts_v5.parts(p.intersection(h))] if p.interiors else [p])]
    assert not any(p.interiors for p in profile['step_pockets'])
    return profile


def emit_laps(feature, sketch):
    plane = lambda z: dict(type='offset', base=dict(type='origin', name='XY'), distance=str(z))
    cut = lambda d: dict(convention='total_distance', direction='positive', distance=str(d))
    top, bottom, whole = seam_v5.PLATE_TOP_Z, seam_v5.PLATE_BOTTOM_Z, dict(type='all')
    lap_z, seat = round(top - TAB_T, 6), round(top - CB_D, 6)
    axis = [0.0, 0.0, 1.0]
    for name, (tab, pocket, (x, y)) in LAPS.items():
        sk = sketch(f'SK_LAP_{name}_POCKET', plane(lap_z), [pocket])
        feature('extrude', f'LAP_{name}_POCKET_R', sketch=sk, profiles=whole, extent=cut(TAB_T + 1), operation='cut', targets=[R])
        sk = sketch(f'SK_LAP_{name}_TAB', plane(lap_z), [tab])
        feature('extrude', f'LAP_{name}_TAB_L', sketch=sk, profiles=whole, extent=cut(TAB_T), operation='join', targets=[L])
        for body, d in ((L, TAB_CLEAR_D), (R, seam_v5.M2_CLEAR_D)):
            feature('cylinder', f'LAP_{name}_M2_CLEAR_{body[6]}', axis=axis, base=[x, y, bottom - 1], height=str(top - bottom + 2),
                    radius=str(d / 2), operation='cut', participants=[body])
        feature('cylinder', f'LAP_{name}_M2_HEAD', axis=axis, base=[x, y, seat], height='3', radius=str(HEAD_D / 2),
                operation='cut', participants=[L])
        sk = sketch(f'SK_LAP_{name}_NUT', plane(bottom - 0.5), [seam_v5.hexagon(x, y, NUT_AF)])
        feature('extrude', f'LAP_{name}_NUT_POCKET_R', sketch=sk, profiles=whole, extent=cut(0.5 + NUT_D), operation='cut', targets=[R])
        screw, nut = f'REF_M2_LAP_{name}', f'REF_M2_LAP_{name}_NUT'
        feature('cylinder', screw, axis=axis, base=[x, y, seat - seam_v5.SCREW_L], body_names=[screw], height=str(seam_v5.SCREW_L),
                operation='new_body', radius='1')
        feature('cylinder', f'{screw}_HEAD_JOIN', axis=axis, base=[x, y, seat], height=str(seam_v5.SCREW_HEAD_H), operation='join',
                participants=[screw], radius=str(seam_v5.SCREW_HEAD_D / 2))
        z = round(bottom + NUT_D - seam_v5.NUT_H, 6)
        sk = sketch(f'{nut}_SK', plane(z), [seam_v5.hexagon(x, y, seam_v5.REF_NUT_AF)])
        feature('extrude', f'{nut}_HEX', sketch=sk, profiles=whole, extent=cut(seam_v5.NUT_H), operation='new_body', body_names=[nut])
        feature('cylinder', f'{nut}_THREAD_VOID', axis=axis, base=[x, y, z - 0.2], height='2', operation='cut', participants=[nut],
                radius='1')


def plan_report(profile):
    """Walls and clearances in plan, before SolidCraft; raises below the MJF wall."""
    keys, out = openings(), {}
    so = {n: Point(a) for n, (_, a, _) in mounts_v5.SO_ANCHORS.items()}
    rabbet_rear = 94.967 - (seam_v5.RABBET_INNER_Y - seam_v5.PLATE_FRONT_Y)
    for name, (tab, pocket, screw) in LAPS.items():
        t, p, s = Polygon(tab), Polygon(pocket), Point(screw)
        out[name] = dict(
            pocket_to_opening=round(p.distance(keys), 3), pocket_to_rear_rabbet=round(rabbet_rear - p.bounds[3], 3),
            head_seat_to_tab_edge=round(t.exterior.distance(s) - HEAD_D / 2, 3), under_head=round(TAB_T - CB_D, 3),
            floor=round(5 - TAB_T, 3), over_nut=round(5 - TAB_T - NUT_D, 3), head_top_below_cover=round(CB_D - seam_v5.SCREW_HEAD_H, 3),
            nut_to_mount=round(Point(screw).buffer(2.31).distance(unary_union(profile['pads'])), 3),
            screw_to_SO3=round(s.distance(so['SO3']), 2))
        r = out[name]
        assert min(r['pocket_to_opening'], r['under_head'], r['over_nut'], r['head_seat_to_tab_edge']) >= 1 - 1e-6, (name, r)
        assert r['pocket_to_rear_rabbet'] >= 1 and r['nut_to_mount'] >= 0.3 and r['head_top_below_cover'] >= 0.25, (name, r)
    pads = unary_union(profile['pads']).difference(unary_union(list(profile['inserts'].values())))
    left = box(100, 30, MID_L_EDGE, 82.5).union(box(100, 82.5, seam_v5.L_EDGE_X, 96))
    out['rear_mount'] = dict(pads=len(profile['pads']), area=round(pads.area, 1), under_L=round(pads.intersection(left).area, 1),
                             under_R=round(pads.intersection(box(MID_R_EDGE, 30, 150, 82.5)).area, 1))
    return out


def build():
    archive = zipfile.ZipFile(B.OUTPUT)
    doc, container = json.loads(archive.read('document.json')), archive.read('container.json').decode()
    gone = [f for f in doc['features'] if f['name'].startswith(REMOVED)]
    doc['features'] = [f for f in doc['features'] if not f['name'].startswith(REMOVED)]
    feature, sketch = B.helpers(doc)
    profile = rear_profile()
    report = dict(plan=plan_report(profile))
    print(json.dumps(report, indent=1), flush=True)
    first = doc['next_id']
    emit_laps(feature, sketch)
    mounts_v5.emit(feature, sketch, {'REAR': profile})
    doc['visibility']['hidden_sketches'] += [f['id'] for f in doc['features'] if f['id'] >= first and f['type'] == 'sketch']
    doc['name'] = '46es prototype - three half-laps, no spine'
    seed, pending = B.CACHE / 'seed_lap_v5.sc', B.CACHE / 'lap_v5.sc'
    B.write_seed(doc, container, seed)
    evaluated, seconds = B.evaluate(seed, pending)
    bodies = {b['name']: b for b in evaluated['bodies']}
    assert not any(n == 'PLATE_SPINE_V1' or n.startswith(REMOVED[-4:]) for n in bodies), 'spine parts left'
    for name in (L, R, REAR):
        assert bodies[name]['closed'], name
    volume = mounts_v5.expected_volume(profile)
    assert abs(bodies[REAR]['volume_mm3'] - volume) < 0.002 * volume, (bodies[REAR]['volume_mm3'], volume)
    report.update(model=str(pending), seconds=round(seconds, 1), removed_features=len(gone), bodies=len(bodies),
                  volume_cm3={n: round(bodies[n]['volume_mm3'] / 1000, 2) for n in (L, R, REAR)},
                  bbox={n: bodies[n]['bbox'] for n in (L, R, REAR)})
    write_json(B.CACHE / 'lap_v5.json', report)
    print(json.dumps({k: v for k, v in report.items() if k != 'plan'}, indent=1))


if __name__ == '__main__':
    build()
