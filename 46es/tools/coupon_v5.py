"""Two of the three order-1 test coupons, built from the current parameters: the B coupon (MJF, what is cut into the
plate) and the boss tab (8001 resin, what the cover has). The third, the mate coupon (tools/mate_v5.py), carries what
meets the plate from below or from the side. build_seam_v5.py puts all three into model/ctrl_trials_v5.sc.

2026-11-21 (decision, docs/design.md): order 1 from 9 to 8 parts: rows A and B dropped from the B coupon, three front
seam R pockets on its +Y edge, Ø8 insert bosses, a thin bezel rib in the boss tab.
2026-12-22 (decision): from 8 to 7 parts, more joints tested.
  - B coupon: the insert bosses moved to the mate coupon, so its underside is flat, like the plate's, and a counterbore
    can be bolted onto a mount. The hardware holes went into the free spans between the seam pockets (width 43.5 ->
    33; the length is the order-2 width gate and stays). New: a piece of the plate's rear flange with the rest notch.
  - Boss tab: a piece of the front leg of cover T at its real distances - boss, leg magnet, lip, seam screw relief with
    the thin wall to the window. It lies on the plate end of the mate coupon as the cover lies on the plate.
2026-12-22 (decision, three laps instead of the seam spine): the pockets of the middle and rear laps joined the +Y edge
at their real distances from S1, so the seam rail of the mate coupon closes all three laps in one move. The hardware
holes and S2, S3 moved along the edge to make room; no test was dropped and the outline is unchanged.
check_fits() puts the coupons together (and the B coupon on the real mounts) in plan and height.
"""
import math

from shapely.affinity import affine_transform, rotate, scale, translate
from shapely.geometry import Point, Polygon, box

import cover_pattern_v5
import ctrl_v5
import mate_v5
import mounts_v5
import seam_v5

COUPON, TAB = 'SW_HOLE_SAMPLE', 'BOSS_TAB_SAMPLE'
BODIES = (COUPON, TAB)
COUPON_AT = (0.0, -300.0)          # coupon corner (chamfered orientation corner) in the trials model
TAB_AT = (160.0, -300.0)
COLOR = mate_v5.COLOR

# --- B coupon; positions from its corner. Every range grows away from the chamfer, as S1, S2, S3 do ----------------
POCKET = 16.5                      # upper switch opening (r2 P3), as build_seam_v5.switch_openings
COLUMNS = 7
CHAMFER = 3.0
ROW_C_Y = 12.0                     # centre of the row C switch holes
COUPON_W = 33.0                    # row C, then the seam pockets and the hardware side by side
# Front-seam R pockets on the +Y edge, rotated -90 degrees so that the seam face is the edge: X of the tab's front side
SEAM_R_U0 = {'S1': 5.0, 'S2': 95.2, 'S3': 131.9}
# The middle and rear laps belong to S1: same u0. The edge is straight, so the middle lap moves out by the seam's bend.
LAP_U0, LAP_DX = SEAM_R_U0['S1'], {'REAR': 0.0, 'MID': mate_v5.MID_DX}
HARDWARE_Y = 26.6
HARDWARE = dict(M2=(18.8, 23.0, 27.2, 31.4), M3=(48.8, 54.0, 59.2, 64.4), CB=(109.6, 118.2, 126.8), LEGMAG=(69.3, 73.9, 78.5))
# Counterbores: as far from the +Y edge as SO6 is from the lip rabbet, so the boss tab's lip hangs over the edge
CB_Y = COUPON_W - (mate_v5.SO6[1] - seam_v5.RABBET_INNER_Y)
FLANGE_X, FLANGE_L = 72.675, 24.0  # rear flange piece on the -Y edge: centre (= the rest notch) and length

# --- boss tab: cover T coordinates (px, py) -> tab; boss side up as modelled, so X is mirrored ----------------------
WINDOW_EDGE = ((144.412885, seam_v5.PLATE_FRONT_Y), (140.357, 20.383))    # right window along the front leg of cover T
TAB_X0, TAB_Y1 = 113.0, 22.6       # left edge (past the leg magnet) and rear edge
BOSS_AT = mate_v5.SO6
MAGNETS = (mate_v5.LEGMAG_AT, (118.0, 13.0), (124.0, 13.0))   # flat pockets: the first is the leg magnet of the cover
RELIEF_AT, RELIEF_R, RELIEF_D = seam_v5.PRODUCTION.screw, 2.3, 0.6        # COVER_T_SEAM_M2_RELIEF_V5
RELIEF_WALL = 0.302                # relief to the window, as in cover T (docs/validation.md, 인터페이스 계약)
LIP_W, LIP_H = 2.0, 1.0            # TBD_cover_wall, TBD_cover_lip_H
LIP_X = (mate_v5.LEGMAG_AT[0] + mate_v5.LEGPAD_HALF + 0.3, 136.3)         # v5_lip_relief_clr past the pad .. the seam
TAB_RIB_W = 1.1                    # v5_cover_silhouette_min_rail: the thin bezel
TAB_WIN_X, TAB_WIN_H = (117.5, 135.5), 4.5    # through window that leaves the rib (18 mm, about 1u)
# Cover name on the cosmetic face: (scale, centre). Scale 1 is the cover_L engraving.
TAB_TEXT = {'X1': (1.0, (126.0, 12.5)), 'X1_3': (1.3, (128.0, 6.0))}
TEXT_EDGE = 1.0

PARAMS = [
    # name, expression, comment
    ('SMP_pitch', 'TBD_sw_pitch', '[쿠폰 2026-11-10] B 쿠폰 열 간격 = 키 간격'),
    ('SMP_margin', '6 mm', '[쿠폰] B 쿠폰 좌우 가장자리 ↔ 첫 열 칸 경계'),
    ('SMP_L', f'{COLUMNS} * SMP_pitch + 2 * SMP_margin', '[쿠폰] B 쿠폰 길이 X(주문 2 폭 판정의 기준)'),
    ('SMP_W', f'{COUPON_W:g} mm', '[쿠폰 2026-12-22] B 쿠폰 폭 Y(행 C + 이음 R 포켓 3종과 그 사이의 나사·자석 자리)'),
    ('SMP_T', 'TBD_plate_T', '[쿠폰 2026-11-10] B 쿠폰 판 두께 = plate 두께(옛 10은 FDM 최소 크기. MJF는 5×5×5)'),
    ('SMP_upper', 'TBD_upper_plate_T', '[쿠폰] 행 C 상부 16.5 개구 층 = v5 upper plate 층'),
    ('SMP_ledge', 'TBD_sw_ledge_T', '[쿠폰] 홀 층(걸쇠가 걸리는 남김) 두께'),
    ('SMP_hole_step', '0.1 mm', '[쿠폰] 스위치 홀 단계'),
    ('SMP_hole_min', 'TBD_sw_hole - 3 * SMP_hole_step', '[쿠폰] 열 0 홀. 열 3이 TBD_sw_hole'),
    ('SMP_pocket', f'{POCKET:g} mm', '[쿠폰] 행 C 상부/아래 개구 = r2 P3 16.5'),
    ('SMP_m2_step', '0.2 mm', '[쿠폰] M2 구멍 단계'),
    ('SMP_m2_min', 'split_M2_clear_D - 2 * SMP_m2_step', '[쿠폰] M2 구멍 첫 값. 셋째가 split_M2_clear_D'),
    ('SMP_m3_step', '0.2 mm', '[쿠폰] M3 관통 단계'),
    ('SMP_m3_min', 'TBD_so_screw_D + TBD_so_clr - 2 * SMP_m3_step', '[쿠폰] M3 관통 첫 값 = mount 관통홀. 셋째가 plate M3 구멍'),
    ('SMP_cb_step', '0.2 mm', '[쿠폰] 카운터보어 단계'),
    ('SMP_cb_min', 'TBD_so_head_D - SMP_cb_step', '[쿠폰] 카운터보어 첫 값. 둘째가 plate 카운터보어(보스 편측 여유 0.2/0.3/0.4)'),
    ('SMP_legmag_step', '0.1 mm', '[쿠폰] plate 다리 자석 포켓 단계'),
    ('SMP_legmag_min', 'TBD_magnet_D + 2 * v5_legmag_plate_clr - SMP_legmag_step',
     '[쿠폰 2026-11-10] plate 다리 자석 포켓(MJF) 첫 값. 둘째가 plate 포켓 Ø3.3'),
    ('SMP_tab_T', 'TBD_cover_T', '[쿠폰 2026-11-10] 보스 탭 두께 = 커버 두께(옛 10은 FDM 최소 크기)'),
    ('SMP_magf_step', '0.1 mm', '[쿠폰] 보스 탭 평면 자석 포켓 단계'),
    ('SMP_magf_min', 'TBD_magnet_D + 2 * TBD_magnet_clr', '[쿠폰] 보스 탭 평면 자석 포켓 첫 값 = 커버 다리 자석 포켓'),
]


def add_params(doc):
    names = {p['name'] for p in doc['params']}
    for name, expr, comment in PARAMS:
        assert name not in names, name
        doc['params'].append(dict(name=name, expr=expr, comment=comment, model=False, unit='mm'))


def with_params(values):
    """The production values plus the SMP_* parameters worked out here, for checks that run without SolidCraft."""
    out = dict(values)
    for name, expr, _ in PARAMS:
        out[name] = float(eval(expr.replace(' mm', ''), {'__builtins__': {}}, out))
    return out


def _num(x):
    return round(float(x), 6)


def _seam_to_coupon(px, py, u0):
    """Plate seam coordinates to coupon XY: -90 degrees, the seam face of plate R on the +Y edge."""
    X, Y = COUPON_AT
    return (_num(X + u0 + (py - seam_v5.TAB_Y[0])),
            _num(Y + COUPON_W - (px - seam_v5.R_EDGE_X)))


def lap_pockets():
    """{name: (pocket, screw, lap)} of the middle and rear laps in coupon XY."""
    out = {}
    for name, lap in seam_v5.LAPS.items():
        move = lambda px, py: _seam_to_coupon(px + LAP_DX[name], py, LAP_U0)
        out[name] = [move(*q) for q in lap.pocket], move(*lap.screw), lap
    return out


def _cover_to_tab(px, py):
    """Cover T plan coordinates to the tab, which lies boss side up (turned about Y)."""
    return _num(TAB_AT[0] + WINDOW_EDGE[0][0] - px), _num(TAB_AT[1] + py - seam_v5.PLATE_FRONT_Y)


def _tab_box(x0, y0, x1, y1):
    (a, b), (c, d) = _cover_to_tab(x0, y0), _cover_to_tab(x1, y1)
    return box(min(a, c), min(b, d), max(a, c), max(b, d))


def tab_outline():
    (x_front, y0), (x_rear, y_rear) = WINDOW_EDGE
    return [_cover_to_tab(x, y) for x, y in [(TAB_X0, y0), (x_front, y0), (x_rear, y_rear), (x_rear, TAB_Y1), (TAB_X0, TAB_Y1)]]


def text_shape(size, centre):
    """The cover name scaled about its centre, mirrored in X (it is read from the face printed down), at `centre`
    in the trials model."""
    shape = cover_pattern_v5.text_shape()
    cx, cy = cover_pattern_v5.TEXT_AT
    shape = scale(shape, -size, size, origin=(cx, cy))
    return translate(shape, centre[0] - cx, centre[1] - cy)


def tab_texts():
    return {name: text_shape(size, _cover_to_tab(*centre)) for name, (size, centre) in TAB_TEXT.items()}


def relief_box():
    """Plan box around the seam screw relief, for the thin wall scan (export_print_v5.write_engravings)."""
    x, y = _cover_to_tab(*RELIEF_AT)
    return [x - 3.0, y - 3.0, x + 3.0, y + 3.0]


def notch():
    """(length, height) of the rest notch in the rear flange."""
    r = mate_v5.REST
    return r['tenon_L'] + 2 * r['fit'], r['tenon_H'] + r['fit_Z']


def emit(feature, sketch, doc):
    """The B coupon and the boss tab, after the mate coupon."""
    X, Y = (_num(v) for v in COUPON_AT)
    col = lambda c: f'{X} + SMP_margin + SMP_pitch * {c + 0.5}'
    hole = lambda c: f'(SMP_hole_min + {c} * SMP_hole_step)'
    plane = lambda z: dict(type='offset', base=dict(type='origin', name='XY'), distance=str(z))
    cut_ext = lambda d: dict(convention='total_distance', direction='positive', distance=str(d))

    def centred(name, cx, cy, sx, sy, z0, h):
        feature('box', name, corner=[f'({cx}) - ({sx}) / 2', f'({cy}) - ({sy}) / 2', z0], length=sx, width=sy,
                height=h, operation='cut', participants=[COUPON])

    def plan_box(name, shape, z0, h, body, op):
        x0, y0, x1, y1 = (_num(v) for v in shape.bounds)
        feature('box', name, corner=[x0, y0, z0], length=str(_num(x1 - x0)), width=str(_num(y1 - y0)), height=h,
                operation=op, participants=[body])

    def cyl(name, x, y, d, z0, h, body=COUPON, op='cut'):
        feature('cylinder', name, axis=[0.0, 0.0, 1.0], base=[_num(x), _num(y), z0], height=h, radius=f'({d}) / 2',
                operation=op, participants=[body])

    feature('box', 'SMP_BASE', corner=[X, Y, 0.0], length='SMP_L', width='SMP_W', height='SMP_T',
            operation='new_body', body_names=[COUPON])
    doc['appearances']['bodies'][COUPON] = dict(name='Custom', color=COLOR, opacity=1.0)

    # Row C: the v5 plate layers (16.5 upper 1.7, hole ledge 1.5, 16.5 relief 1.8)
    row_c_y = _num(Y + ROW_C_Y)
    for c in range(COLUMNS):
        centred(f'SMP_HOLE_C{c}', col(c), row_c_y, hole(c), hole(c), -1.0, 'SMP_T + 2')
        centred(f'SMP_UPPER_C{c}', col(c), row_c_y, 'SMP_pocket', 'SMP_pocket', 'SMP_T - SMP_upper', 'SMP_upper + 1')
        centred(f'SMP_RELIEF_C{c}', col(c), row_c_y, 'SMP_pocket', 'SMP_pocket', -1.0, 'SMP_T - SMP_upper - SMP_ledge + 1')

    # Hardware: M2, M3, counterbores from the top over the M3 hole, plate leg magnet pockets from the top
    y_h, y_cb = Y + HARDWARE_Y, Y + CB_Y
    for i, x in enumerate(HARDWARE['M2']):
        cyl(f'SMP_M2_{i}', X + x, y_h, f'SMP_m2_min + {i} * SMP_m2_step', -1.0, 'SMP_T + 2')
    for i, x in enumerate(HARDWARE['M3']):
        cyl(f'SMP_M3_{i}', X + x, y_h, f'SMP_m3_min + {i} * SMP_m3_step', -1.0, 'SMP_T + 2')
    for i, x in enumerate(HARDWARE['CB']):
        cyl(f'SMP_CB_{i}', X + x, y_cb, f'SMP_cb_min + {i} * SMP_cb_step', 'SMP_T - TBD_so_cb_D', 'TBD_so_cb_D + 1')
        cyl(f'SMP_CB_HOLE_{i}', X + x, y_cb, 'TBD_so_screw_D + TBD_so_clr', -1.0, 'SMP_T + 2')
    for i, x in enumerate(HARDWARE['LEGMAG']):
        cyl(f'SMP_LEGMAG_{i}', X + x, y_h, f'SMP_legmag_min + {i} * SMP_legmag_step',
            'SMP_T - TBD_magnet_T - TBD_magnet_clr', 'TBD_magnet_T + TBD_magnet_clr + 1')

    # Front-seam R pockets (S1, S2, S3) on the +Y edge, for the seam tab of the mate coupon
    for name, u0 in SEAM_R_U0.items():
        variant = seam_v5.VARIANTS[name]
        _, pocket = seam_v5.outlines(variant)
        sk = sketch(f'SK_SMP_SEAM_{name}_POCKET', plane(f'SMP_T - {variant.tab_T:g}'),
                    [[_seam_to_coupon(px, py, u0) for px, py in pocket]])
        feature('extrude', f'SMP_SEAM_{name}_POCKET', sketch=sk, profiles=dict(type='all'),
                extent=cut_ext(variant.tab_T + 1.0), operation='cut', targets=[COUPON])
        cyl(f'SMP_SEAM_{name}_M2', *_seam_to_coupon(*variant.screw, u0), str(seam_v5.M2_CLEAR_D), -1.0, 'SMP_T + 2')
        sk = sketch(f'SK_SMP_SEAM_{name}_NUT', plane(-0.5),
                    [[_seam_to_coupon(px, py, u0) for px, py in seam_v5.hexagon(*variant.screw, variant.nut_AF)]])
        feature('extrude', f'SMP_SEAM_{name}_NUT', sketch=sk, profiles=dict(type='all'),
                extent=cut_ext(0.5 + variant.nut_D), operation='cut', targets=[COUPON])

    # Middle and rear laps, at their distances from S1
    for name, (pocket, at, lap) in lap_pockets().items():
        sk = sketch(f'SK_SMP_SEAM_{name}_POCKET', plane(f'SMP_T - {lap.tab_T:g}'), [pocket])
        feature('extrude', f'SMP_SEAM_{name}_POCKET', sketch=sk, profiles=dict(type='all'), extent=cut_ext(lap.tab_T + 1.0),
                operation='cut', targets=[COUPON])
        cyl(f'SMP_SEAM_{name}_M2', *at, str(seam_v5.M2_CLEAR_D), -1.0, 'SMP_T + 2')
        sk = sketch(f'SK_SMP_SEAM_{name}_NUT', plane(-0.5), [nut_pocket(at, lap.nut_AF)])
        feature('extrude', f'SMP_SEAM_{name}_NUT', sketch=sk, profiles=dict(type='all'), extent=cut_ext(0.5 + lap.nut_D),
                operation='cut', targets=[COUPON])

    # Rear flange of the plate with the rest notch, on the -Y edge
    length, height = notch()
    feature('box', 'SMP_FLANGE', corner=[_num(X + FLANGE_X - FLANGE_L / 2), Y, '-split_flange_H'], length=str(FLANGE_L),
            width='split_flange_W', height='split_flange_H + 0.5', operation='join', participants=[COUPON])
    feature('box', 'SMP_FLANGE_NOTCH', corner=[_num(X + FLANGE_X - length / 2), Y - 0.5, '-split_flange_H - 0.5'],
            length=str(_num(length)), width='split_flange_W + 1', height=str(_num(height + 0.5)), operation='cut',
            participants=[COUPON])

    c = CHAMFER                                   # orientation mark: the column 0 corner
    sk = sketch('SK_SMP_CORNER', plane(-0.5), [[(X - 1, Y - 1), (X + c + 1, Y - 1), (X - 1, Y + c + 1)]])
    feature('extrude', 'SMP_CORNER', sketch=sk, profiles=dict(type='all'),
            extent=cut_ext('SMP_T + 1'), operation='cut', targets=[COUPON])

    # Boss tab, boss side up as modelled (printed as modelled, cosmetic face down)
    sk = sketch('SK_SMP_TAB', plane(0), [tab_outline()])
    feature('extrude', 'SMP_TAB_BASE', sketch=sk, profiles=dict(type='all'), extent=cut_ext('SMP_tab_T'),
            operation='new_body', body_names=[TAB])
    doc['appearances']['bodies'][TAB] = dict(name='Custom', color=[200, 220, 235], opacity=0.6)
    plan_box('SMP_TAB_LIP', _tab_box(LIP_X[0], seam_v5.PLATE_FRONT_Y, LIP_X[1], seam_v5.PLATE_FRONT_Y + LIP_W),
             'SMP_tab_T - 0.5', 'TBD_cover_lip_H + 0.5', TAB, 'join')
    boss = _cover_to_tab(*BOSS_AT)
    cyl('SMP_TAB_BOSS', *boss, 'TBD_cover_boss_D', 'SMP_tab_T - 0.5', 'TBD_cover_boss_H + 0.5', body=TAB, op='join')
    cyl('SMP_TAB_BOSS_MAGNET', *boss, 'TBD_magnet_D + 2 * TBD_magnet_clr',
        'SMP_tab_T + TBD_cover_boss_H - TBD_magnet_T - TBD_magnet_clr', 'TBD_magnet_T + TBD_magnet_clr + 1', body=TAB)
    for i, at in enumerate(MAGNETS):
        cyl(f'SMP_TAB_MAG_{i}', *_cover_to_tab(*at), f'SMP_magf_min + {i} * SMP_magf_step',
            'SMP_tab_T - TBD_magnet_T - TBD_magnet_clr', 'TBD_magnet_T + TBD_magnet_clr + 1', body=TAB)
    cyl('SMP_TAB_SEAM_RELIEF', *_cover_to_tab(*RELIEF_AT), str(2 * RELIEF_R), f'SMP_tab_T - {RELIEF_D:g}',
        str(RELIEF_D + 0.5), body=TAB)
    plan_box('SMP_TAB_BEZEL_WINDOW', _tab_box(TAB_WIN_X[0], TAB_Y1 - TAB_RIB_W - TAB_WIN_H, TAB_WIN_X[1], TAB_Y1 - TAB_RIB_W),
             -1.0, 'SMP_tab_T + 2', TAB, 'cut')
    for name, shape in tab_texts().items():
        loops, outers, n = [], [], 0
        for outer, islands in cover_pattern_v5._loops(shape):
            outers.append([f'l{n + j + 1}' for j in range(len(outer))])
            for loop in [outer, *islands]:
                loops.append(loop)
                n += len(loop)
        sk = sketch(f'SK_SMP_TAB_TEXT_{name}', plane(0), loops)
        feature('extrude', f'SMP_TAB_TEXT_{name}', sketch=sk, profiles=dict(type='curves', loops=outers),
                extent=cut_ext(cover_pattern_v5.DEPTH), operation='cut', targets=[TAB])


def nut_pocket(at, across_flats):
    """Closed nut pocket of a lap in coupon XY, turned with the seam."""
    return [(_num(at[0] + y), _num(at[1] - x)) for x, y in seam_v5.hexagon(0.0, 0.0, across_flats)]


def solids(values):
    """{body: [('add' | 'cut', plan shape or (x, y, diameter), z0, z1)]} in feature order, from the evaluated
    parameters: the expected volume, the plan walls and the fit checks all read this."""
    v = values
    (X, Y), p, m, T = COUPON_AT, v['SMP_pitch'], v['SMP_margin'], v['SMP_T']
    L, W, ledge0 = COLUMNS * p + 2 * m, v['SMP_W'], T - v['SMP_upper'] - v['SMP_ledge']
    bore, magnet = v['TBD_so_screw_D'] + v['TBD_so_clr'], v['TBD_magnet_T'] + v['TBD_magnet_clr']
    c = CHAMFER
    coupon = [('add', Polygon([(X + c, Y), (X + L, Y), (X + L, Y + W), (X, Y + W), (X, Y + c)]), 0.0, T)]
    square = lambda i, s: box(X + m + p * (i + .5) - s / 2, Y + ROW_C_Y - s / 2, X + m + p * (i + .5) + s / 2, Y + ROW_C_Y + s / 2)
    for i in range(COLUMNS):
        coupon += [('cut', square(i, v['SMP_hole_min'] + i * v['SMP_hole_step']), 0.0, T),
                   ('cut', square(i, POCKET), 0.0, ledge0), ('cut', square(i, POCKET), T - v['SMP_upper'], T)]
    h = Y + HARDWARE_Y
    coupon += [('cut', (X + x, h, v['SMP_m2_min'] + i * v['SMP_m2_step']), 0.0, T) for i, x in enumerate(HARDWARE['M2'])]
    coupon += [('cut', (X + x, h, v['SMP_m3_min'] + i * v['SMP_m3_step']), 0.0, T) for i, x in enumerate(HARDWARE['M3'])]
    for i, x in enumerate(HARDWARE['CB']):
        coupon += [('cut', (X + x, Y + CB_Y, bore), 0.0, T),
                   ('cut', (X + x, Y + CB_Y, v['SMP_cb_min'] + i * v['SMP_cb_step']), T - v['TBD_so_cb_D'], T)]
    coupon += [('cut', (X + x, h, v['SMP_legmag_min'] + i * v['SMP_legmag_step']), T - magnet, T)
               for i, x in enumerate(HARDWARE['LEGMAG'])]
    for name, u0 in SEAM_R_U0.items():
        s = seam_v5.VARIANTS[name]
        move = lambda points: Polygon([_seam_to_coupon(px, py, u0) for px, py in points])
        coupon += [('cut', move(seam_v5.outlines(s)[1]), T - s.tab_T, T),
                   ('cut', (*_seam_to_coupon(*s.screw, u0), seam_v5.M2_CLEAR_D), 0.0, T),
                   ('cut', move(seam_v5.hexagon(*s.screw, s.nut_AF)), 0.0, s.nut_D)]
    for pocket, at, lap in lap_pockets().values():
        coupon += [('cut', Polygon(pocket), T - lap.tab_T, T), ('cut', (*at, seam_v5.M2_CLEAR_D), 0.0, T),
                   ('cut', Polygon(nut_pocket(at, lap.nut_AF)), 0.0, lap.nut_D)]
    (length, height), fx, H = notch(), X + FLANGE_X, v['split_flange_H']
    coupon += [('add', box(fx - FLANGE_L / 2, Y, fx + FLANGE_L / 2, Y + v['split_flange_W']), -H, 0.0),
               ('cut', box(fx - length / 2, Y, fx + length / 2, Y + v['split_flange_W']), -H, height - H)]

    t, boss_h, boss = v['SMP_tab_T'], v['TBD_cover_boss_H'], _cover_to_tab(*BOSS_AT)
    tab = [('add', Polygon(tab_outline()), 0.0, t),
           ('add', _tab_box(LIP_X[0], seam_v5.PLATE_FRONT_Y, LIP_X[1], seam_v5.PLATE_FRONT_Y + LIP_W), t, t + LIP_H),
           ('add', (*boss, v['TBD_cover_boss_D']), t, t + boss_h),
           ('cut', (*boss, v['SMP_magf_min']), t + boss_h - magnet, t + boss_h)]
    tab += [('cut', (*_cover_to_tab(*at), v['SMP_magf_min'] + i * v['SMP_magf_step']), t - magnet, t) for i, at in enumerate(MAGNETS)]
    tab += [('cut', (*_cover_to_tab(*RELIEF_AT), 2 * RELIEF_R), t - RELIEF_D, t),
            ('cut', _tab_box(TAB_WIN_X[0], TAB_Y1 - TAB_RIB_W - TAB_WIN_H, TAB_WIN_X[1], TAB_Y1 - TAB_RIB_W), 0.0, t)]
    tab += [('cut', Polygon(o, i), 0.0, cover_pattern_v5.DEPTH)
            for s in tab_texts().values() for o, i in cover_pattern_v5._loops(s)]
    return {COUPON: coupon, TAB: tab}


def expected(values):
    """{body: (volume, (x0, y0, z0, x1, y1, z1))} from the evaluated parameters."""
    out = {}
    for body, items in solids(values).items():
        added = [(mate_v5.plan(shape).bounds, z0, z1) for op, shape, z0, z1 in items if op == 'add']
        low = [min(b[k] for b, _, _ in added) for k in (0, 1)] + [min(z for _, z, _ in added)]
        high = [max(b[k] for b, _, _ in added) for k in (2, 3)] + [max(z for _, _, z in added)]
        out[body] = (mate_v5.slab_volume(items), (*low, *high))
    return out


def walls(values):
    """Material left between features in plan or height (mm); every one must keep the MJF / resin wall."""
    v = values
    X, Y = COUPON_AT
    plate = solids(values)[COUPON]
    edge = Polygon([(X, Y), (X + v['SMP_L'], Y), (X + v['SMP_L'], Y + v['SMP_W']), (X, Y + v['SMP_W'])])
    holes, pockets = [mate_v5.plan(s) for op, s, _, z1 in plate if op == 'cut' and z1 > 0 and isinstance(s, tuple)], []
    screws = [Point(_seam_to_coupon(*s.screw, SEAM_R_U0[n])) for n, s in seam_v5.VARIANTS.items()]
    screws += [Point(at) for _, at, _ in lap_pockets().values()]
    holes = [h for h in holes if not any(h.contains(p) for p in screws)]
    # a counterbore and its bore share one place
    holes = [h for h in holes if not any(o is not h and o.contains(h) for o in holes)]
    for n, s in seam_v5.VARIANTS.items():
        pockets.append(Polygon([_seam_to_coupon(*q, SEAM_R_U0[n]) for q in seam_v5.outlines(s)[1]]))
    pockets += [Polygon(pocket) for pocket, _, _ in lap_pockets().values()]
    openings = [s for op, s, z0, _ in plate if op == 'cut' and z0 == 0.0 and not isinstance(s, tuple)
                and abs(s.area - POCKET ** 2) < 1e-6]
    apart = lambda a, b: min(p.distance(q) for p in a for q in b if p is not q)
    out = dict(
        hardware_between=apart(holes, holes), hardware_to_edge=min(edge.exterior.distance(h) for h in holes),
        hardware_to_row_C=apart(holes, openings), hardware_to_seam=apart(holes, pockets), seam_to_row_C=apart(pockets, openings),
        seam_between=apart(pockets, pockets), seam_to_end=min(min(p.bounds[0] - X, X + v['SMP_L'] - p.bounds[2]) for p in pockets),
        row_C_front=ROW_C_Y - POCKET / 2, switch_cells=v['SMP_pitch'] - POCKET, ledge=v['SMP_ledge'],
        under_counterbore=v['SMP_T'] - v['TBD_so_cb_D'], over_leg_magnet=v['SMP_T'] - v['TBD_magnet_T'] - v['TBD_magnet_clr'],
        seam_nut_to_edge=min(s.screw[0] - s.nut_AF / 2 - seam_v5.R_EDGE_X for s in seam_v5.VARIANTS.values()),
        flange_over_notch=v['split_flange_H'] - notch()[1], flange_beside_notch=(FLANGE_L - notch()[0]) / 2)
    names = list(tab_texts().values())
    tab, relief = Polygon(tab_outline()), Point(_cover_to_tab(*RELIEF_AT)).buffer(RELIEF_R, quad_segs=256)
    pocket = [mate_v5.circle(*_cover_to_tab(*at), v['SMP_magf_min'] + i * v['SMP_magf_step']) for i, at in enumerate(MAGNETS)]
    window = _tab_box(TAB_WIN_X[0], TAB_Y1 - TAB_RIB_W - TAB_WIN_H, TAB_WIN_X[1], TAB_Y1 - TAB_RIB_W)
    others = [window, relief, mate_v5.circle(*_cover_to_tab(*BOSS_AT), v['TBD_cover_boss_D'])]
    resin = dict(
        boss_magnet_wall=(v['TBD_cover_boss_D'] - v['SMP_magf_min']) / 2, tab_bezel_rib=TAB_RIB_W,
        tab_magnet_to_edge=min(tab.exterior.distance(q) for q in pocket), tab_magnet_between=apart(pocket, pocket + others),
        text_to_tab_edge=min(tab.exterior.distance(s) for s in names), text_to_window=min(window.distance(s) for s in names),
        text_between=apart(names, names))
    relief_wall = tab.exterior.distance(relief)
    return {k: round(x, 3) for k, x in out.items()}, {k: round(x, 3) for k, x in resin.items()}, round(relief_wall, 3)


def _section(items, z):
    out = Polygon()
    for op, shape, z0, z1 in items:
        if z0 < z < z1:
            out = out.union(mate_v5.plan(shape)) if op == 'add' else out.difference(mate_v5.plan(shape))
    return out


def _place(items, plan=lambda s: s, z=lambda h: h):
    """The items moved by a plan transform and a height map (which may turn the part over)."""
    out = []
    for op, shape, z0, z1 in items:
        a, b = sorted((round(z(z0), 6), round(z(z1), 6)))
        out.append((op, plan(mate_v5.plan(shape)), a, b))
    return out


def _overlap(a, b):
    """Largest plan overlap (mm2) of two placed item lists over the heights they share."""
    span = [(min(i[2] for i in items if i[0] == 'add'), max(i[3] for i in items if i[0] == 'add')) for items in (a, b)]
    low, high = max(s[0] for s in span), min(s[1] for s in span)
    zs = sorted({low, high, *(z for i in (*a, *b) for z in i[2:] if low < z < high)})
    return max((_section(a, (p + q) / 2).intersection(_section(b, (p + q) / 2)).area
                for p, q in zip(zs, zs[1:]) if q - p > 1e-6), default=0.0)


def check_fits(values):
    """Every way the coupons (and the B coupon and a mount) are put together, as solids: no overlap anywhere, so nothing
    but the joint under test touches. Heights are those of the first-named part."""
    parts, mate = solids(values), mate_v5.items()
    coupon, tab = parts[COUPON], parts[TAB]
    T, t, top = values['SMP_T'], values['SMP_tab_T'], mate_v5.TOP_Z
    X, Y = COUPON_AT
    report = {}

    # 1. seam tab of the mate coupon in the pockets: tops flush
    seated = {}
    for name, u0 in SEAM_R_U0.items():
        ax, ay = mate_v5.from_plate(seam_v5.R_EDGE_X, seam_v5.TAB_Y[0])
        bx, by = _seam_to_coupon(seam_v5.R_EDGE_X, seam_v5.TAB_Y[0], u0)
        seated[name] = _place(coupon, lambda s: translate(s, ax - bx, ay - by), lambda z: z + top - T)
        report[f'seam_{name}'] = _overlap(mate, seated[name])

    # 1b. all three laps at once: the seam rail in S1, MID and REAR, turned as plate R meets plate L
    (ax, ay), (bx, by) = mate_v5.on_rail(seam_v5.R_EDGE_X, seam_v5.TAB_Y[0]), _seam_to_coupon(seam_v5.R_EDGE_X, seam_v5.TAB_Y[0], LAP_U0)
    closed = _place(coupon, lambda s: translate(rotate(s, 90, origin=(bx, by)), ax - bx, ay - by), lambda z: z + top - T)
    report['seam_three_laps'] = _overlap(mate, closed)

    # 2. boss tab on the plate end, with the seam closed: cosmetic face up, boss in the SO6 counterbore
    # (tab (tx, ty) -> plate (-tx, ty) -> mate (ty, tx), turned over)
    (x0, y0), (x1, y1) = _cover_to_tab(*BOSS_AT), mate_v5.from_plate(*BOSS_AT)
    cover = _place(tab, lambda s: affine_transform(s, [0, 1, 1, 0, x1 - y0, y1 - x0]), lambda z: top + t - z)
    report['cover_on_mate'] = _overlap(mate, cover)
    for name, items in seated.items():
        report[f'cover_on_seam_{name}'] = _overlap(items, cover)

    # 3. boss tab on the counterbores of the B coupon, lip over the +Y edge
    for i, x in enumerate(HARDWARE['CB']):
        turn = lambda s: translate(scale(s, 1, -1, origin=(x0, y0)), X + x - x0, Y + CB_Y - y0)
        report[f'cover_on_counterbore_{i}'] = _overlap(coupon, _place(tab, turn, lambda z: T + t - z))

    # 4. rear flange of the B coupon on the rest block (the mate coupon turned over: height = TOP_Z - Z)
    turned = _place(mate, lambda s: scale(s, -1, 1, origin=(mate_v5.REST_X, 0)), lambda z: top - z)
    on_rest = _place(coupon, lambda s: translate(s, mate_v5.REST_X - X - FLANGE_X, mate_v5.rest_face() - Y), lambda z: z + top)
    report['flange_on_rest'] = _overlap(turned, on_rest)

    # 5. B coupon bolted onto each insert boss of the mate coupon, +Y edge towards the snap seats
    centre = X + HARDWARE['CB'][1], Y + CB_Y
    for i in range(len(mate_v5.INSERT_D)):
        put = lambda s: translate(rotate(s, 180, origin=centre), 2 * mate_v5.REST_X - mate_v5.insert_x(i) - centre[0],
                                  mate_v5.INSERT_Y - centre[1])
        report[f'stack_on_insert_{i}'] = _overlap(turned, _place(coupon, put, lambda z: z + top))

    # 6. B coupon bolted onto a real mount: the plan turns (0, 90, 180, 270) that keep its flange off the mount
    turns = {}
    for profile in mounts_v5.profiles().values():
        solid = [('add', shape, z0, z1) for z0, z1, shape in mounts_v5.layers(profile)]
        for so, (_, at, _) in mounts_v5.SO_ANCHORS.items():
            if not profile['outline'].contains(Point(at)):
                continue
            turns[so] = [a for a in (0, 90, 180, 270) if _overlap(solid, _place(
                coupon, lambda s: translate(rotate(s, a, origin=centre), at[0] - centre[0], at[1] - centre[1]),
                lambda z: z + seam_v5.PLATE_BOTTOM_Z)) < 1e-6]
    assert max(report.values()) < 1e-6, report
    assert set(turns) == set(mounts_v5.SO_ANCHORS) and all(turns.values()), turns
    return dict(overlap_mm2={k: round(x, 6) for k, x in report.items()}, stack_on_mount_turns=turns)


def check(evaluated, production_values, windows=()):
    """Both coupons are closed single bodies with the volume and box of their parameters; the parameters follow the
    production model; walls keep the material limits; everything that is put together fits. Returns the report."""
    values = {q['name']: q['value'] for q in evaluated['params'] if q.get('value') is not None}
    for name in ('TBD_plate_T', 'TBD_upper_plate_T', 'TBD_sw_ledge_T', 'TBD_sw_hole', 'TBD_so_cb_D', 'TBD_so_head_D',
                 'TBD_cover_boss_D', 'TBD_cover_T', 'TBD_magnet_D', 'v5_legmag_plate_clr', 'split_flange_W', 'split_flange_H'):
        assert abs(values[name] - production_values[name]) < 1e-9, (name, values[name], production_values[name])
    assert all(abs(x - values[name]) < 1e-9 for name, x in with_params(values).items()), 'with_params differs from the CAD'
    assert abs(values['SMP_T'] - values['SMP_upper'] - values['SMP_ledge'] - production_values['TBD_sw_notch_H']) < 1e-9
    for name, number in (('v5_cover_silhouette_min_rail', TAB_RIB_W), ('TBD_cover_wall', LIP_W), ('TBD_cover_lip_H', LIP_H)):
        assert abs(production_values[name] - number) < 1e-9, (name, production_values[name], number)
    bodies = {b['name']: b for b in evaluated['bodies']}
    report = {}
    for name, (volume, bbox) in expected(values).items():
        b = bodies[name]
        got = tuple(b['bbox']['min']) + tuple(b['bbox']['max'])
        assert b['closed'] and all(abs(g - e) < 1e-4 for g, e in zip(got, bbox)), (name, got, bbox)
        assert abs(b['volume_mm3'] - volume) / volume < 1e-4, (name, b['volume_mm3'], volume)
        report[name] = dict(volume_mm3=round(b['volume_mm3'], 3), expected_mm3=round(volume, 3),
                            size=[round(bbox[k + 3] - bbox[k], 3) for k in range(3)])
    mjf, resin, relief_wall = walls(values)
    assert min(mjf.values()) >= 1.0 - 1e-9 and min(resin.values()) >= 0.8 - 1e-9 and resin['text_to_tab_edge'] >= TEXT_EDGE, (mjf, resin)
    assert abs(relief_wall - RELIEF_WALL) < 0.002, relief_wall
    if windows:          # the tab's slanted edge is the window edge of cover T
        edges = [Polygon(w).exterior for w in windows]
        assert min(max(e.distance(Point(q)) for q in WINDOW_EDGE) for e in edges) < 1e-3, WINDOW_EDGE
        assert abs(min(e.distance(Point(RELIEF_AT)) for e in edges) - RELIEF_R - relief_wall) < 0.002, relief_wall
    report['walls_mm'] = dict(mjf, **resin, seam_relief_to_window=relief_wall)
    report['fits'] = check_fits(values)
    steps = lambda key, n: [round(values[f'SMP_{key}_min'] + i * values[f'SMP_{key}_step'], 3) for i in range(n)]
    report['ranges'] = dict(
        hole=steps('hole', COLUMNS), m2=steps('m2', 4), m3=steps('m3', 4), counterbore=steps('cb', 3),
        plate_leg_magnet=steps('legmag', 3), seam_R_fit=[v.fit for v in seam_v5.VARIANTS.values()],
        seam_R_nut_AF=[v.nut_AF for v in seam_v5.VARIANTS.values()], insert_hole=list(mate_v5.INSERT_D),
        tab_flat_magnet=steps('magf', 3), tab_bezel_rib_mm=TAB_RIB_W,
        tab_text_stroke=[round(cover_pattern_v5.stroke() * s, 3) for s, _ in TAB_TEXT.values()],
        tab_text_rib=[round(cover_pattern_v5.rib() * s, 3) for s, _ in TAB_TEXT.values()])
    return report
