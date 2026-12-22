"""Assembly diagrams (SVG) drawn from the generator sources instead of by hand.

Geometry comes from the same modules that build the CAD: the Pro Micro frame, pads and snap bracket from
tools/ctrl_v5.py, switch positions and pins from tools/mounts_v5.py (make_key_dxf), mount outlines from the
mount drawing, plate extents from the evaluated review model. The matrix comes from
firmware/46es_kbfirmware.json and guide/matrix_v5.json (switch number -> firmware key).

Views use the guide's conventions: "bottom" = the module turned over about X as on the bench
(+X right, front -Y at the top); "top" = seen from above (+X right, back +Y at the top).
"""
import html
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'tools'))

import ctrl_v5 as c  # noqa: E402
from make_key_dxf import load_keys, rect  # noqa: E402
import hardware_v5 as hw  # noqa: E402
from mounts_v5 import (CASE_ANCHORS, MX_CONTACT_SIZE, MX_CONTACTS, MX_GUIDES, REAR_MOUNT, REAR_WIRE_W, REAR_WIRE_Y,  # noqa: E402
                       SO_ANCHORS, SO_BORE_D, SO_PLATES, profiles as mount_profiles)
import seam_v5  # noqa: E402

FONT = "IBM Plex Sans KR, Malgun Gothic, Apple SD Gothic Neo, Noto Sans KR, sans-serif"
MONO = "IBM Plex Mono, Consolas, Menlo, monospace"
ROW_COLORS = ('#d55e00', '#0072b2', '#009e73', '#cc79a7')       # Okabe-Ito: R0..R3
COL_INK, COL_SOFT = '#334155', '#e2e8f0'
INK, MUTED, RULE = '#1a2128', '#56626e', '#c9d1d9'
PLATE, PLATE_EDGE = '#eef1ee', '#9aa49f'
RISK, RISK_SOFT = '#ae352e', '#f6dedb'
BOARD, PAD_GOLD = '#24564a', '#d9a640'
ACCENT = '#0e6a75'
LEGENDS = {'BSPC': '⌫', 'PGUP': 'PgUp', 'PGDN': 'PgDn', 'SCLN': ';', 'QUOT': "'", 'COMM': ',', 'DOT': '.', 'SLSH': '/',
           'ESC': 'Esc', 'TAB': 'Tab', 'LCTL': 'Ctrl', 'LGUI': 'Win', 'RALT': 'AltGr', 'UP': '↑', 'LEFT': '←',
           'DOWN': '↓', 'RGHT': '→', 'SPC': 'Spc'}


def esc(s):
    return html.escape(str(s), quote=True)


def svg(width, height, body, label):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" width="{width:.0f}" '
            f'height="{height:.0f}" role="img" aria-label="{esc(label)}" font-family="{FONT}">'
            f'<rect width="100%" height="100%" fill="#ffffff"/>{body}</svg>\n')


def text(x, y, s, size=14, fill=INK, anchor='middle', weight=400, mono=False, extra=''):
    family = f' font-family="{MONO}"' if mono else ''
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}" dominant-baseline="middle"{family}{extra}>{esc(s)}</text>')


def poly(points, fill='none', stroke='none', width=1.0, extra=''):
    pts = ' '.join(f'{x:.1f},{y:.1f}' for x, y in points)
    return f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"{extra}/>'


def line(points, stroke=INK, width=2.0, extra=''):
    pts = ' '.join(f'{x:.1f},{y:.1f}' for x, y in points)
    return (f'<polyline points="{pts}" fill="none" stroke="{stroke}" stroke-width="{width}" stroke-linecap="round" '
            f'stroke-linejoin="round"{extra}/>')


def box(x0, y0, x1, y1, **kw):
    return poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], **kw)


def chip(x, y, s, fill, ink='#ffffff', w=40, h=22, size=13):
    return (f'<rect x="{x - w / 2:.1f}" y="{y - h / 2:.1f}" width="{w}" height="{h}" rx="5" fill="{fill}"/>'
            + text(x, y + .5, s, size, ink, weight=700, mono=True))


def arrow(x0, y0, x1, y1, color=ACCENT, width=3.0, head=10):
    a = math.atan2(y1 - y0, x1 - x0)
    tip = [(x1, y1), (x1 - head * math.cos(a - .45), y1 - head * math.sin(a - .45)),
           (x1 - head * math.cos(a + .45), y1 - head * math.sin(a + .45))]
    back = (x1 - head * .7 * math.cos(a), y1 - head * .7 * math.sin(a))
    return line([(x0, y0), back], color, width) + poly(tip, fill=color)


HATCH = ('<defs><pattern id="hatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
         f'<line x1="0" y1="0" x2="0" y2="7" stroke="{RISK}" stroke-width="1.4" opacity=".55"/></pattern>'
         '<pattern id="empty" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
         f'<line x1="0" y1="0" x2="0" y2="8" stroke="{RULE}" stroke-width="2"/></pattern></defs>')


# ------------------------------------------------------------------ data
def legend(code):
    kid, fields = code['id'], code['fields']
    if kid in ('SFT_T()', 'ALT_T()'):
        inner = legend(fields[0])
        return f"{inner}/{'⇧' if kid.startswith('SFT') else 'Alt'}"
    if kid == 'LT()':
        return f'{legend(fields[1])}/L{fields[0]}'
    if kid == 'MO()':
        return f'MO{fields[0]}'
    name = kid.removeprefix('KC_')
    return LEGENDS.get(name, name)


def load(ctx):
    fw = json.loads((ROOT / 'firmware/46es_kbfirmware.json').read_text(encoding='utf-8-sig'))['keyboard']
    mapping = json.loads((HERE / 'matrix_v5.json').read_text(encoding='utf-8'))
    fkeys = {k['id']: k for k in fw['keys']}
    keys = load_keys(.693, .667)
    s2k = {int(s): k for s, k in mapping['switch_to_key'].items()}
    if sorted(s2k) != list(range(1, len(keys) + 1)) or sorted(s2k.values()) != sorted(fkeys):
        raise SystemExit('diagrams: matrix_v5.json must map every CAD switch to one firmware key')
    out = []
    for n, key in enumerate(keys, 1):
        f = fkeys[s2k[n]]
        out.append(dict(n=n, x=key['x'], y=key['y'], rot=key['rot'], w=key['w_u'], row=f['row'], col=f['col'],
                        legend=legend(f['keycodes'][0]), fw_w=f['state']['w'], fw_x=f['state']['x'], fw_y=f['state']['y']))
    for k in out:
        if k['w'] in (1.25, 2.0) and k['fw_w'] != k['w']:
            raise SystemExit(f"diagrams: switch {k['n']} is {k['w']}u but firmware key is {k['fw_w']}u")
    for r in range(3):   # the alpha rows run left to right in CAD X, half by half
        cols = [k['col'] for k in sorted((k for k in out if k['row'] == r), key=lambda k: k['x'])]
        if cols != sorted(cols):
            raise SystemExit(f'diagrams: firmware row {r} is out of X order on the plate: {cols}')
    by_legend = {k['legend']: k for k in out}
    # Esc/Tab and the arrows: above in the firmware display (its y grows to the front) = further back on the plate
    for back, front in (('Esc', 'Tab'), ('↑', '↓'), ('↑', '←'), ('↑', '→'), ('←', '↓'), ('→', '↓')):
        a, b = by_legend[back], by_legend[front]
        if not (a['fw_y'] < b['fw_y'] and a['y'] > b['y']):
            raise SystemExit(f"diagrams: {back} (switch {a['n']}) must lie behind {front} (switch {b['n']}), as in the firmware display")
    # the CAD this page shows must be the one the generator modules describe
    for name, value in [('TBD_ctrl_X', c.PCB_X), ('TBD_ctrl_Y', c.PCB_Y), ('ctrl5_hook_e', c.HOOK_E)]:
        if name in ctx.params and abs(ctx.params[name] - value) > 1e-3:
            raise SystemExit(f'diagrams: {name} is {ctx.params[name]} in the review CAD but {value} in ctrl_v5.py')
    pins = fw['pins']
    role = {name: f'R{i}' for i, name in enumerate(pins['row'])} | {name: f'C{i}' for i, name in enumerate(pins['col'])}
    return out, pins, role


def pad_side_name(side):
    # Component side faces -Z and USB points -X: the TX0 header (pin-out row 0) is then on the +Y edge.
    return ('RAW', 1) if side < 0 else ('TX', 0)


def pad_table(role):
    rows = []
    for side in (-1, 1):
        label, index = pad_side_name(side)
        y = c.PCB_Y + c.PAD_EDGE if side < 0 else c.PCB_Y + c.PCB_W - c.PAD_EDGE
        for n, name in enumerate(c.PINOUT[index], 1):
            rows.append(dict(side=side, header=label, n=n, name=name, role=role.get(name),
                             x=c.PCB_X + c.PAD_X0 + c.PAD_PITCH * (n - 1), y=y))
    return rows


def role_color(r):
    return ROW_COLORS[int(r[1:])] if r and r.startswith('R') else COL_INK


def greedy_path(points):
    best = None
    for start in range(len(points)):
        left, path = list(range(len(points))), []
        cur = left.pop(start)
        path.append(cur)
        total = 0.0
        while left:
            nxt = min(left, key=lambda j: math.dist(points[cur], points[j]))
            total += math.dist(points[cur], points[nxt])
            left.remove(nxt)
            path.append(nxt)
            cur = nxt
        if best is None or total < best[0]:
            best = (total, path)
    return [points[i] for i in best[1]]


# ------------------------------------------------------------------ wiring map
def wiring_map(ctx, keys, pins, role):
    plates = [ctx.bodies[n]['bbox'] for n in ('PLATE_L_SPLIT_V1', 'PLATE_R_SPLIT_V1')]
    x_lo = min(b['min'][0] for b in plates) - 6
    x_hi = max(b['max'][0] for b in plates) + 6
    y_lo = min(b['min'][1] for b in plates) - 6
    y_hi = max(b['max'][1] for b in plates) + 6
    S, top = 4.0, 8.0
    W = (x_hi - x_lo) * S

    def P(x, y):        # bottom view: front (-Y) up, +X right
        return ((x - x_lo) * S, top + (y - y_lo) * S)

    def shape(geom, **kw):
        return poly([P(*p) for p in list(geom.exterior.coords)[:-1]], **kw)

    body = [HATCH]
    for b in plates:
        body.append(box(*P(b['min'][0], b['min'][1]), *P(b['max'][0], b['max'][1]), fill=PLATE, stroke=PLATE_EDGE,
                        width=1.5))
    seam = ctx.params.get('split_center_X', (plates[0]['max'][0] + plates[1]['min'][0]) / 2)
    body.append(line([P(seam, y_lo + 4), P(seam, y_hi - 4)], PLATE_EDGE, 1.5, ' stroke-dasharray="6 5"'))
    for suffix, prof in mount_profiles().items():
        name = prof['mount']
        if name in ctx.bodies:
            bb = ctx.bodies[name]['bbox']
            ox0, oy0, ox1, oy1 = prof['outline'].bounds
            if max(abs(ox0 - bb['min'][0]), abs(oy0 - bb['min'][1]), abs(ox1 - bb['max'][0]), abs(oy1 - bb['max'][1])) > .8:
                raise SystemExit(f'diagrams: mount outline {suffix} does not match {name} in the review CAD')
        body.append(shape(prof['outline'], fill='url(#hatch)', stroke=RISK, width=1.2, extra=' stroke-opacity=".7"'))
    rear, half = ctx.bodies[REAR_MOUNT]['bbox'], REAR_WIRE_W / 2
    for gy in REAR_WIRE_Y:                   # open channels under the seam
        body.append(box(*P(rear['min'][0] - 1.5, gy - half), *P(rear['max'][0] + 1.5, gy + half), fill=ACCENT))
    f = c.frame()
    body.append(box(*P(f['x0'], f['y0']), *P(f['x1'], f['y1']), fill=BOARD, stroke='#10302a', width=1.5))
    body.append(box(*P(f['x0'] - .75, f['yc'] - 3.8), *P(f['x0'] + 5.4, f['yc'] + 3.8), fill='#b9c2c9'))
    for pad in pad_table(role):
        cx, cy = P(pad['x'], pad['y'])
        color = role_color(pad['role']) if pad['role'] else '#8b949c'
        body.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{3.6 if pad["role"] else 2.6}" fill="{color}" '
                    f'stroke="#ffffff" stroke-width="1"/>')
    for label, y in (('RAW', f['y0'] + 3.4), ('TX', f['y1'] - 3.4)):
        hx, hy = P(f['x0'] + 7.0, y)
        body.append(text(hx, hy, label, 11, '#ffffff', 'start', 700))

    def beside(k, ox, oy):      # a point in the key's own frame, so wires pass beside its labels
        a = math.radians(k['rot'])
        return k['x'] + ox * math.cos(a) - oy * math.sin(a), k['y'] + ox * math.sin(a) + oy * math.cos(a)

    # wires: rows per plate half (solid, below the labels), columns (dashed, left of the labels)
    for r in range(4):
        for half_keys in ([k for k in keys if k['row'] == r and k['x'] < seam], [k for k in keys if k['row'] == r and k['x'] >= seam]):
            if len(half_keys) > 1:
                body.append(line([P(*p) for p in greedy_path([beside(k, 0, 5.3) for k in half_keys])],
                                 ROW_COLORS[r], 4.0, ' opacity=".9"'))
    for col in range(12):
        ck = [k for k in keys if k['col'] == col]
        if len(ck) > 1:
            body.append(line([P(*p) for p in greedy_path([beside(k, -5.0, 0) for k in ck])], COL_INK, 2.0,
                             ' stroke-dasharray="5 4" opacity=".8"'))
    for k in keys:
        corners = [P(*p) for p in rect(k['x'], k['y'], 13.98, 13.98, k['rot'])]
        color = ROW_COLORS[k['row']]
        body.append(poly(corners, fill=color, stroke=color, width=1.5, extra=' fill-opacity=".16"'))
        cx, cy = P(k['x'], k['y'])
        body.append(text(cx, cy - 6, k['legend'], 15 if len(k['legend']) < 4 else 12, INK, weight=700))
        body.append(text(cx, cy + 12, f"C{k['col']}", 11, COL_INK, mono=True))
    map_h = top + (y_hi - y_lo) * S
    # legend strip
    y = map_h + 26
    pads = {p['name']: p for p in pad_table(role)}
    items = []
    for i, name in enumerate(pins['row']):
        items.append((f'R{i}', ROW_COLORS[i], f"{name} · {pads[name]['header']} {pads[name]['n']}"))
    for i, name in enumerate(pins['col']):
        items.append((f'C{i}', COL_INK, f"{name} · {pads[name]['header']} {pads[name]['n']}"))
    per_row = 8
    cell = W / per_row
    for i, (tag, color, desc) in enumerate(items):
        gx = 14 + (i % per_row) * cell
        gy = y + (i // per_row) * 30
        body.append(chip(gx + 20, gy, tag, color))
        body.append(text(gx + 46, gy, desc, 12, INK, 'start', mono=True))
    y += 3 * 30 + 6
    marks = [(box(14, y - 9, 38, y + 9, fill='url(#hatch)', stroke=RISK, width=1.2), 'mount 자리 · 배선이 지나면 안 됨'),
             (box(14, y - 4, 38, y + 4, fill=ACCENT), f'가운데 뒤 mount의 배선 통로 Y {" · ".join(f"{g:.0f}" for g in REAR_WIRE_Y)} · 행 선이 이음을 건너는 곳'),
             (line([(14, y), (38, y)], ROW_COLORS[0], 4), '실선 = 행 선(색), 점선 = 열 선(C 번호)')]
    for i, (mark, desc) in enumerate(marks):
        gx = 14 + i * (W / 3)
        body.append(f'<g transform="translate({gx - 14:.1f},0)">{mark}</g>')
        body.append(text(gx + 32, y, desc, 12, INK, 'start'))
    return svg(W, y + 20, ''.join(body), 'plate 아랫면 배선 지도: 행·열과 Pro Micro 핀')


# ------------------------------------------------------------------ Pro Micro pin map
def pinmap(view, role):
    S, mx, band = 20.0, 34.0, 88.0
    W = c.PCB_L * S + 2 * mx
    H = c.PCB_W * S + 2 * band

    def P(x, y):
        u = (x - c.PCB_X) * S + mx
        v = (y - c.PCB_Y) if view == 'component' else (c.PCB_Y + c.PCB_W - y)
        return u, band + v * S

    body = [box(*P(c.PCB_X, c.PCB_Y), *P(c.PCB_X + c.PCB_L, c.PCB_Y + c.PCB_W), fill=BOARD, stroke='#10302a', width=2)]
    if view == 'component':
        for name, ((x, y), (l, w), _) in c.COMPONENTS.items():
            fill = '#c3cbd2' if name in ('USB', 'CRYSTAL') else '#3b4148'
            body.append(box(*P(c.PCB_X + x, c.PCB_Y + y), *P(c.PCB_X + x + l, c.PCB_Y + y + w), fill=fill, stroke='#20262b', width=1))
        (mx0, my0), side, _ = c.MCU
        cx, cy = P(c.PCB_X + mx0, c.PCB_Y + my0)
        r = side / math.sqrt(2) * S
        body.append(poly([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill='#15181b'))
        body.append(text(cx, cy, '칩', 13, '#c3cbd2'))
    else:
        (x, y), (l, w), _ = c.COMPONENTS['USB']
        body.append(box(*P(c.PCB_X + x, c.PCB_Y + y), *P(c.PCB_X + x + l, c.PCB_Y + y + w), stroke='#c3cbd2', width=1.5,
                        extra=' stroke-dasharray="5 4"'))
        ux, uy = P(c.PCB_X + 2.3, c.PCB_Y + 9)
        body.append(text(ux, uy, 'USB(반대면)', 11, '#c3cbd2'))
    for pad in pad_table(role):
        cx, cy = P(pad['x'], pad['y'])
        r = pad['role']
        ring = role_color(r) if r else '#8b949c'
        body.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{c.PAD_R * S:.1f}" fill="{PAD_GOLD}" stroke="{ring}" '
                    f'stroke-width="{4 if r else 1.5}"/>'
                    f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{.48 * S:.1f}" fill="#ffffff"/>')
        outward = -1 if cy < band + c.PCB_W * S / 2 else 1
        inner = cy - outward * 28
        body.append(text(cx, inner, pad['n'], 12, '#cfe3dc', mono=True))
        name_y = cy + outward * 36
        body.append(text(cx, name_y, pad['name'], 13, INK if r or pad['name'] in ('RST', 'GND') else '#9aa3ab',
                         weight=600, mono=True))
        if r:
            body.append(chip(cx, cy + outward * 62, r, role_color(r)))
        elif pad['name'] == 'RST':
            body.append(chip(cx, cy + outward * 62, '리셋', '#ffffff', RISK, 40, 22, 12)
                        .replace('fill="#ffffff"/>', f'fill="#ffffff" stroke="{RISK}"/>', 1))
    for side in (-1, 1):
        header, _ = pad_side_name(side)
        y = c.PCB_Y + c.PAD_EDGE if side < 0 else c.PCB_Y + c.PCB_W - c.PAD_EDGE
        hx, hy = P(c.PCB_X + 1.25, y)
        body.append(text(hx, hy, header, 13, '#ffffff', weight=700))
    # edge hints in the same view as the 3D/2D drawings
    edge_top, edge_bottom = (('앞(케이스 앞)', '뒤') if view == 'component' else ('뒤', '앞(케이스 앞)'))
    body.append(text(mx, 14, f'↑ {edge_top}', 11, MUTED, 'start'))
    body.append(text(mx, H - 12, f'↓ {edge_bottom}', 11, MUTED, 'start'))
    face = '부품면(케이스 바닥 쪽)' if view == 'component' else '납땜면(plate 쪽 · 전선을 붙이는 면)'
    return svg(W, H, ''.join(body), f'Pro Micro {face} 핀 배치')


# ------------------------------------------------------------------ diode
def diode():
    W, H = 620, 250
    b = []
    b.append(line([(70, 40), (70, 210)], COL_INK, 5, ' stroke-dasharray="9 6"'))
    b.append(text(70, 228, '열 선(C)', 13, COL_INK, weight=600))
    b.append(line([(70, 110), (160, 110)], INK, 3))
    b.append(box(160, 80, 250, 140, fill='#f3f5f1', stroke=INK, width=2))
    b.append(text(205, 110, '스위치', 14, INK, weight=600))
    b.append(f'<circle cx="160" cy="110" r="5" fill="{PAD_GOLD}"/><circle cx="250" cy="110" r="5" fill="{PAD_GOLD}"/>')
    b.append(line([(250, 110), (320, 110)], INK, 3))
    # diode body with cathode band on the row side
    b.append('<rect x="320" y="96" width="110" height="28" rx="12" fill="#d6913a"/>')
    b.append('<rect x="404" y="96" width="16" height="28" fill="#1a1a1a"/>')
    b.append(line([(430, 110), (510, 110)], INK, 3))
    b.append(line([(510, 40), (510, 210)], ROW_COLORS[1], 6))
    b.append(text(510, 228, '행 선(R)', 13, ROW_COLORS[1], weight=600))
    b.append(arrow(412, 62, 412, 92, RISK, 3, 10))
    b.append(text(412, 48, '검은 띠 = 행 쪽', 14, RISK, weight=700))
    b.append(arrow(110, 160, 470, 160, ACCENT, 2.5, 10))
    b.append(text(290, 182, '전류: 열 → 스위치 → 다이오드 → 행 (COL2ROW)', 13, ACCENT, weight=600))
    return svg(W, H, ''.join(b), '다이오드 방향: 띠가 행 쪽')


# ------------------------------------------------------------------ snap bracket
def snap_panels():
    f = c.frame()
    x0, x1, y0, y1 = f['x0'], f['x1'], f['y0'], f['y1']
    zc, zs = f['zc'], f['zs']
    S = 13.0
    out = []

    # ① side view X-Z, module upside down on the bench (plate at the bottom)
    X0, X1, Z0, Z1 = 109.0, 152.0, -3.0, 10.0

    def P(x, z):
        return (x - X0) * S + 10, (z - Z0) * S + 30

    def bench(parts, tilt=0.0):
        b = []
        b.append(box(*P(X0 + 1, 8.0), *P(X1 - 1, 10.0), fill=PLATE, stroke=PLATE_EDGE, width=1.5))
        b.append(text(P(X0 + 2, 9)[0], P(X0 + 2, 9)[1], 'plate (아래가 스위치)', 11, MUTED, 'start'))
        b.append(box(*P(c.SHOULDER_X0, c.ROOF_Z), *P(x1 + c.CLR + c.WALL, c.ROOF_TOP), fill='#9aa0a8'))
        b.append(box(*P(c.BLOCK_X0, c.SUPPORT_Z), *P(c.BLOCK_X1, c.ROOF_Z), fill='#9aa0a8'))
        b.append(box(*P(x1 + c.CLR, c.TAB_Z), *P(x1 + c.CLR + c.WALL, c.ROOF_TOP), fill='#9aa0a8'))
        b.append(box(*P(x1 - c.END_D, c.CATCH_Z - c.LIP_FLAT), *P(x1 + c.CLR, c.CATCH_Z), fill='#7c838c'))
        b.append(box(*P(x1 - c.END_D, c.SUPPORT_Z), *P(x1 + c.CLR, c.ROOF_Z), fill='#9aa0a8'))
        b.append(box(*P(c.SHOULDER_X0, c.LOW_Z), *P(x0 - c.CLR, c.ROOF_Z), fill='#9aa0a8'))
        b.append(box(*P(c.ARM_FREE_X, c.TAB_Z), *P(c.ARM_ROOT_X, c.ROOF_Z), stroke='#5f6770', width=1.5,
                     extra=' stroke-dasharray="5 4"'))
        # board and its parts, rotated about the +X end under the lip
        px, pz = x1 - .9, (zc + zs) / 2
        a = math.radians(tilt)

        def R(x, z):
            dx, dz = x - px, z - pz
            return P(px + dx * math.cos(a) - dz * math.sin(a), pz + dx * math.sin(a) + dz * math.cos(a))

        b.append(poly([R(x0, zc), R(x1, zc), R(x1, zs), R(x0, zs)], fill=BOARD, stroke='#10302a', width=1.5))
        for name, ((x, _), (l, _), depth) in c.COMPONENTS.items():
            fill = '#c3cbd2' if name in ('USB', 'CRYSTAL') else '#3b4148'
            b.append(poly([R(x0 + x, zc - depth), R(x0 + x + l, zc - depth), R(x0 + x + l, zc), R(x0 + x, zc)], fill=fill))
        (mxx, _), side, depth = c.MCU
        half = side / math.sqrt(2)
        b.append(poly([R(x0 + mxx - half, zc - depth), R(x0 + mxx + half, zc - depth), R(x0 + mxx + half, zc), R(x0 + mxx - half, zc)], fill='#15181b'))
        b.extend(parts(P, R))
        return b

    def first(P, R):
        b = [arrow(*P(x0 + 10, -2.2), *P(x1 - 5, -1.1), ACCENT, 3, 11),
             text(P(x0 + 12, -2.6)[0], P(x0 + 12, -2.6)[1] - 4, 'USB 반대쪽 끝을 끝 립 아래로', 14, ACCENT, 'start', 700)]
        lx, lz = P(x1 - .3, c.CATCH_Z - c.LIP_FLAT)
        b.append(text(lx, lz - 12, '끝 립', 12, INK, 'end', 600))
        return b

    def second(P, R):
        b = [arrow(*P(x0 + 2.5, -3.0), *P(x0 + 2.5, -.6), ACCENT, 3.5, 12),
             text(P(x0 + 4.5, -2.4)[0], P(x0 + 4.5, -2.4)[1], 'USB 쪽을 눌러 딸깍', 14, ACCENT, 'start', 700)]
        ax, az = P(c.ARM_ROOT_X + .6, c.SUPPORT_Z + 1.2)
        b.append(text(ax, az, '← 점선: 양옆 암', 11, MUTED, 'start'))
        return b

    W1, H1 = (X1 - X0) * S + 20, (Z1 - Z0) * S + 40
    out.append((svg(W1, H1, ''.join(bench(first, tilt=8.0)), '스냅 끼우기 1: USB 반대쪽 끝을 끝 립 아래로'),
                '① 모듈을 뒤집어 놓고, USB 반대쪽 끝을 기울여 끝 립 아래로 넣는다(옆에서 본 모습).'))
    out.append((svg(W1, H1, ''.join(bench(second)), '스냅 끼우기 2: USB 쪽을 누른다'),
                '② USB 쪽을 누르면 양옆 암이 벌어졌다가 PCB 긴 변 위로 걸린다.'))

    # ③ section Y-Z near the arm lips: the arm flexes out and snaps back over the board edge
    Y0, Y1 = y0 - 5.0, y1 + 5.0
    S2 = 13.0

    def Q(y, z):
        return (y - Y0) * S2 + 10, (z - Z0) * S2 + 30

    b = [box(*Q(Y0 + .5, 8.0), *Q(Y1 - .5, 10.0), fill=PLATE, stroke=PLATE_EDGE, width=1.5),
         box(*Q(y0 - 3.8, c.ROOF_Z), *Q(y1 + 3.8, c.ROOF_TOP), fill='#9aa0a8')]
    for sgn, edge in ((-1, y0), (1, y1)):
        inner = edge + sgn * c.CLR
        arm = (inner, inner + sgn * c.ARM_T_TIP)
        rail = (arm[1] + sgn * c.STOP_GAP, arm[1] + sgn * (c.STOP_GAP + 1.2))
        b.append(box(*Q(min(rail), c.LOW_Z), *Q(max(rail), c.ROOF_Z), fill='#c6cbd1'))
        b.append(box(*Q(min(arm), c.TAB_Z), *Q(max(arm), c.ROOF_Z - .6), fill='#9aa0a8'))
        tip = edge - sgn * c.HOOK_E
        b.append(poly([Q(inner, c.CATCH_Z), Q(tip, c.CATCH_Z), Q(tip, c.CATCH_Z - c.LIP_FLAT + .45),
                       Q(inner, c.CATCH_Z - c.LIP_FLAT - .45)], fill='#7c838c'))
        flex = sgn * (c.HOOK_E + c.CLR)
        b.append(box(*Q(min(arm) + flex, c.TAB_Z), *Q(max(arm) + flex, c.ROOF_Z - .6), stroke='#5f6770', width=1.5,
                     extra=' stroke-dasharray="4 4"'))
        b.append(arrow(*Q((arm[0] + arm[1]) / 2, 3.0), *Q((arm[0] + arm[1]) / 2 + flex * 1.8, 3.0), RISK, 2.5, 8))
        b.append(box(*Q(edge - sgn * 1.5 if sgn > 0 else edge, c.SUPPORT_Z), *Q(edge if sgn > 0 else edge + 1.5, c.ROOF_Z),
                     fill='#9aa0a8'))
    b.append(box(*Q(y0, zc), *Q(y1, zs), fill=BOARD, stroke='#10302a', width=1.5))
    lx, lz = Q(y0 + .2, c.CATCH_Z - c.LIP_FLAT)
    b.append(text(lx + 4, lz - 16, f'걸림 {c.HOOK_E:g}', 13, INK, 'start', 700))
    mx_, mz_ = Q((y0 + y1) / 2, zc - 1.6)
    b.append(text(mx_, mz_, '부품면(위로)', 12, INK))
    b.append(text(Q((y0 + y1) / 2, 9.0)[0], Q((y0 + y1) / 2, 9.0)[1], 'plate', 11, MUTED))
    W3, H3 = (Y1 - Y0) * S2 + 20, (Z1 - Z0) * S2 + 40
    out.append((svg(W3, H3, ''.join(b), '스냅 단면: 암이 벌어졌다가 걸린다'),
                f'단면. 점선은 끼울 때 벌어진 암(바깥으로 {c.HOOK_E + c.CLR:.1f}), 립은 PCB 가장자리를 {c.HOOK_E:g} 덮는다.'))

    # ④ bench view (module upside down): release and the two pegs to clip
    BX0, BX1, BY0, BY1 = 101.0, 156.0, 6.0, 42.0
    S4 = 11.0

    def T(x, y):
        return (x - BX0) * S4 + 10, (y - BY0) * S4 + 10

    b = [HATCH]
    for key in load_keys(.693, .667):
        if not (BX0 - 8 < key['x'] < BX1 + 8 and BY0 - 8 < key['y'] < BY1 + 8):
            continue
        b.append(poly([T(*p) for p in rect(key['x'], key['y'], 13.98, 13.98, key['rot'])], fill='#f1f2ee', stroke='#a6ada9', width=1.2))
    reach = c.CLR + c.ARM_T_TIP + c.STOP_GAP + 1.2
    b.append(box(*T(c.SHOULDER_X0, y0 - reach), *T(c.BLOCK_X1, y1 + reach), fill='#d1d5da'))
    b.append(box(*T(c.BLOCK_X1, f['yc'] - c.STRIP_HALF), *T(x1 + c.CLR + c.WALL, f['yc'] + c.STRIP_HALF), fill='#d1d5da'))
    b.append(box(*T(x0, y0), *T(x1, y1), fill=BOARD, stroke='#10302a', width=1.5))
    (ux, uy), (ul, uw), _ = c.COMPONENTS['USB']
    b.append(box(*T(x0 + ux, y0 + uy), *T(x0 + ux + ul, y0 + uy + uw), fill='#c3cbd2'))
    for sgn, edge in ((-1, y0), (1, y1)):
        inner = edge + sgn * c.CLR
        b.append(box(*T(c.ARM_FREE_X, inner), *T(c.ARM_ROOT_X, inner + sgn * c.ARM_T_TIP), fill='#7c838c'))
        b.append(box(*T(c.ARM_FREE_X, edge - sgn * c.HOOK_E), *T(c.ARM_FREE_X + c.LIP_L, inner), fill='#5f6770'))
        sx, sy = T(c.ARM_FREE_X + 1.2, inner + sgn * c.ARM_T_TIP)
        b.append(arrow(sx, sy, sx, sy + sgn * 34, RISK, 3, 10))
    b.append(text(*T(c.ARM_FREE_X + 3.0, y0 - 4.6), '① 암 끝을 바깥으로', 13, RISK, 'start', 700))
    b.append(arrow(*T(x0 + 6, f['yc']), *T(x0 - 8, f['yc']), ACCENT, 3.5, 12))
    b.append(text(*T(x0 - 2, f['yc'] - 2.6), '② 들어서 뺀다', 13, ACCENT, 'end', 700))
    for n, side in sorted(c.CLIPPED_PEGS):
        key = load_keys(.693, .667)[n - 1]
        a = math.radians(key['rot'])
        for gx, r in MX_GUIDES[1:]:
            px, py = key['x'] + gx * math.cos(a), key['y'] + gx * math.sin(a)
            cut = (gx > 0) == (side > 0)
            cx, cy = T(px, py)
            b.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * S4:.1f}" fill="{RISK if cut else "#a6ada9"}"/>')
            if cut:
                b.append(text(cx + (-14 if n == 1 else 14), cy + 30, f'✂ {n}번 다리', 13, RISK, 'end' if n == 1 else 'start', 700))
    W4, H4 = (BX1 - BX0) * S4 + 20, (BY1 - BY0) * S4 + 20
    out.append((svg(W4, H4, ''.join(b), '스냅 빼기와 자를 스위치 다리'),
                '모듈을 뒤집은 모습. 빨간 점은 처음에 자르는 1번·23번 다리다. 보드를 뺄 때는 양옆 암 끝을 벌리고 USB 쪽을 들어 USB 방향으로 뺀다.'))
    return out


# ------------------------------------------------------------------ magnets
def magnet_panels():
    COVER, COVER_EDGE = '#cfe0f3', '#3f7fd0'

    def panel(n, title, parts, caption):
        b = [text(16, 22, n, 18, ACCENT, 'start', 700), text(44, 22, title, 14, INK, 'start', 700)] + parts
        return svg(300, 210, ''.join(b), title), caption

    def magnet(y):
        return [f'<rect x="133" y="{y}" width="34" height="16" rx="3" fill="#7d8790" stroke="#4a525a" stroke-width="1.5"/>']

    def cover(y):
        """The cover leg with its bottom face at y and a magnet in the pocket of that face."""
        return [box(40, y - 28, 260, y, fill=COVER, stroke=COVER_EDGE, width=1.5),
                box(130, y - 18, 170, y, fill='#ffffff', stroke=COVER_EDGE, width=1.5)] + magnet(y - 17)

    film = lambda y: [line([(104, y), (196, y)], RISK, 2.5)]
    one = cover(100) + [text(150, 60, '커버 아래 다리 끝(포켓이 아래)', 12, MUTED), arrow(150, 142, 150, 106, ACCENT, 2.5, 9),
                        text(150, 160, '에폭시로 먼저 붙이고 굳힌다', 12, INK, weight=600), text(150, 180, '극은 아무 쪽이나 된다', 12, INK)]
    two = cover(88) + film(91.5) + magnet(94) + [
        text(204, 101, '비닐', 12, RISK, 'start', 700), arrow(150, 150, 150, 116, ACCENT, 2.5, 9),
        text(150, 168, '비닐을 대고 짝 자석을 붙인다', 12, INK, weight=600), text(150, 188, '맞는 극으로 저절로 붙는다', 12, INK)]
    three = cover(98) + film(101.5) + magnet(104) + [
        box(30, 150, 270, 176, fill=PLATE, stroke=PLATE_EDGE, width=1.5), box(130, 150, 170, 168, fill='#dfe4df', stroke=PLATE_EDGE, width=1.5),
        line([(133, 165), (167, 165)], ACCENT, 4), text(150, 190, 'plate 앞 가장자리 받침', 11, MUTED),
        arrow(80, 108, 80, 142, ACCENT, 2.5, 9), arrow(220, 108, 220, 142, ACCENT, 2.5, 9), text(150, 52, 'plate 포켓에만 에폭시', 12, INK, weight=600)]
    return [panel('①', '커버 쪽 먼저', one, '① 커버 L·R의 아래 다리 끝 포켓에 자석을 붙이고 굳힌다. 보스 자석 6개도 이때 붙인다.'),
            panel('②', '짝 자석을 붙인다', two, '② 비닐을 사이에 대고 plate 쪽 자석을 붙인다. 비닐은 두 자석이 접착되는 것을 막는다.'),
            panel('③', 'plate에 앉힌다', three, '③ plate 포켓에 에폭시를 바르고 커버를 제자리에 내린다. 굳은 뒤 커버를 들고 비닐을 뗀다.')]


# ------------------------------------------------------------------ electrical test
def test_grid(keys, pins):
    cw, ch, left, top = 58, 42, 96, 70
    grid = {(k['row'], k['col']): k for k in keys}
    W = left + 12 * cw + 20
    b = [HATCH]
    for j, name in enumerate(pins['col']):
        x = left + j * cw + cw / 2
        b.append(chip(x, 24, f'C{j}', COL_INK, w=40))
        b.append(text(x, 50, name, 12, MUTED, mono=True))
    for i, name in enumerate(pins['row']):
        y = top + i * ch + ch / 2
        b.append(chip(28, y, f'R{i}', ROW_COLORS[i], w=40))
        b.append(text(70, y, name, 12, MUTED, mono=True))
        for j in range(12):
            x = left + j * cw
            k = grid.get((i, j))
            if k:
                b.append(box(x + 2, top + i * ch + 2, x + cw - 2, top + (i + 1) * ch - 2, fill=ROW_COLORS[i], stroke=ROW_COLORS[i],
                             width=1, extra=' fill-opacity=".14"'))
                b.append(text(x + cw / 2, y - 5, k['legend'], 14 if len(k['legend']) < 5 else 11, INK, weight=700))
                b.append(text(x + cw / 2, y + 12, f"{k['n']}번", 10, MUTED))
            else:
                b.append(box(x + 2, top + i * ch + 2, x + cw - 2, top + (i + 1) * ch - 2, fill='url(#empty)'))
    y = top + 4 * ch + 34
    b.append(text(16, y, '증상으로 찾기', 14, INK, 'start', 700))
    y += 18
    cases = [('한 칸만 안 됨', '그 스위치·다이오드 납땜', {(1, 2)}),
             ('한 행 전체', '그 행 핀 패드·행 선', {(1, j) for j in range(5)}),
             ('한 열 전체', '그 열 핀 패드·열 선', {(i, 2) for i in range(4)}),
             ('누른 키 외에 다른 키도', '다이오드 방향·빠진 다이오드', {(1, 2), (2, 3)})]
    gw = (W - 20) / 4
    for n, (title, cause, cells) in enumerate(cases):
        gx = 14 + n * gw
        for i in range(4):
            for j in range(5):
                on = (i, j) in cells
                b.append(box(gx + j * 18, y + i * 14, gx + j * 18 + 15, y + i * 14 + 11, fill=RISK if on else '#e3e7eb'))
        b.append(text(gx, y + 72, title, 13, INK, 'start', 700))
        b.append(text(gx, y + 92, f'→ {cause}', 12, MUTED, 'start'))
    return svg(W, y + 110, ''.join(b), '전기 시험표: 4행 × 12열')


# ------------------------------------------------------------------ keycaps
def keycap_map(keys):
    xs = [k['x'] for k in keys]
    ys = [k['y'] for k in keys]
    x_lo, x_hi, y_lo, y_hi = min(xs) - 22, max(xs) + 22, min(ys) - 14, max(ys) + 14
    S = 3.0

    def P(x, y):
        return (x - x_lo) * S, (y_hi - y) * S + 10

    b = []
    for k in keys:
        width = 18.05 + (k['w'] - 1) * 19.05
        wide = k['w'] != 1.0
        b.append(poly([P(*p) for p in rect(k['x'], k['y'], width, 18.05, k['rot'])], fill='#f4d9b8' if wide else '#f1f2ee',
                      stroke='#b0723a' if wide else '#a6ada9', width=1.5 if wide else 1))
        if wide:
            cx, cy = P(k['x'], k['y'])
            b.append(text(cx, cy, f"{k['w']:g}u", 14, '#7a4513', weight=700))
    count = {}
    for k in keys:
        count[k['w']] = count.get(k['w'], 0) + 1
    summary = ' · '.join(f'{w:g}u × {n}' for w, n in sorted(count.items()))
    H = (y_hi - y_lo) * S + 20
    b.append(text(12, H + 8, f'위에서 본 키캡 폭: {summary} · 스태빌라이저 없음', 13, INK, 'start', 600))
    return svg((x_hi - x_lo) * S, H + 24, ''.join(b), '키캡 폭 배치')


# ------------------------------------------------------------------ mounts in the case
MOUNT_FILL, STEEL, BRASS, CASE_FILL, NEW = '#c3c9cf', '#7d8790', '#d6a13a', '#ddd8cd', '#f4d9b8'
MOUNT_LABELS = {'L': '왼쪽', 'R': '오른쪽', 'REAR': '가운데', 'FRONT': '앞'}


def case_map(ctx):
    """Top view: the four mounts, their case screws with the slot direction, the SO seats and the rear bosses."""
    boxes = [ctx.bodies[n]['bbox'] for n in ('PLATE_L_SPLIT_V1', 'PLATE_R_SPLIT_V1')]
    x_lo, x_hi = min(b['min'][0] for b in boxes) - 8, max(b['max'][0] for b in boxes) + 8
    y_lo, y_hi = min(b['min'][1] for b in boxes) - 8, max(b['max'][1] for b in boxes) + 20
    S = 2.5

    def P(x, y):
        return (x - x_lo) * S, (y_hi - y) * S

    W, H = (x_hi - x_lo) * S, (y_hi - y_lo) * S
    b = [box(*P(x_lo + 5, y_hi - 13), *P(x_hi - 5, y_lo + 4), fill='#faf8f3', stroke=CASE_FILL, width=8),
         text(W * .28, 13, '케이스 뒤쪽 (USB)', 14, MUTED), text(W * .33, H - 30, '케이스 앞쪽', 14, MUTED)]
    for n in range(1, 5):
        bb = ctx.bodies[f'REF_PSD_REAR_BOSS_{n}']['bbox']
        cx, cy = P((bb['min'][0] + bb['max'][0]) / 2, bb['max'][1])
        r = (bb['max'][0] - bb['min'][0]) / 2 * S
        b.append(f'<path d="M {cx - r:.1f} {cy:.1f} A {r:.1f} {r:.1f} 0 0 0 {cx + r:.1f} {cy:.1f} Z" fill="{CASE_FILL}" stroke="{MUTED}"/>')
        b.append(text(cx, 13, f'보스 {"①②③④"[n - 1]}', 14, INK, weight=700))
    for suffix, prof in mount_profiles().items():
        b.append(poly([P(*q) for q in list(prof['outline'].exterior.coords)[:-1]], fill=MOUNT_FILL, stroke='#5f6770', width=1.4))
    for suffix, (x, y) in {'L': (12.5, 26), 'R': (246, 22), 'REAR': (118, 66), 'FRONT': (160, 20)}.items():
        cx, cy = P(x, y)
        b.append(text(cx + (56 if suffix == 'L' else -50 if suffix == 'REAR' else 0), cy, f'{MOUNT_LABELS[suffix]} mount', 14, ACCENT, weight=700))
    for name, (_, (x, y), axis, half, _) in CASE_ANCHORS.items():
        cx, cy = P(x, y)
        d = (19, 0) if axis == 'X' else (0, 19)
        for sign in (-1, 1):
            b.append(arrow(cx, cy, cx + sign * d[0], cy + sign * d[1], RISK, 2.5, 8))
        b.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5.5" fill="{RISK}"/>')
        right = name not in ('H04', 'H06')
        b.append(text(cx + (28 if right else -28), cy + (16 if name == 'H06' else -14), name, 14, RISK, 'start' if right else 'end', 700))
    for name, (_, (x, y), _) in SO_ANCHORS.items():
        cx, cy = P(x, y)
        b.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{ctx.params["v5_so_insert_D"] / 2 * S:.1f}" fill="{BRASS}" stroke="{INK}"/>')
        b.append(text(cx + (20 if x < 200 else -22), cy, name, 14, INK, 'start' if x < 200 else 'end', 700))
    y = H + 18
    b.append(f'<circle cx="20" cy="{y}" r="7" fill="{RISK}"/>' + text(34, y, '케이스 나사. 화살표 방향으로 자리를 옮길 수 있다', 14, INK, 'start'))
    b.append(f'<circle cx="20" cy="{y + 24}" r="8" fill="{BRASS}" stroke="{INK}"/>' + text(34, y + 24, 'M3 인서트. plate를 고정하는 자리', 14, INK, 'start'))
    return svg(W, H + 60, ''.join(b), 'mount 4개와 케이스 나사 자리')


# ------------------------------------------------------------------ heat-set insert
def insert_panels(ctx):
    v = ctx.params
    D, L, hole, deep = v['v5_so_insert_D'], v['v5_so_insert_H'], v['v5_so_insert_hole_D'], v['v5_so_insert_hole_depth']
    top, S, wall = v['plate_top_Z'] - v['TBD_plate_T'], 15.0, 5.0

    def panel(title, lift, tone, mark, caption, iron=False):
        W, H = 250, 285

        def P(x, z):
            return W / 2 + x * S, H - 34 - z * S

        b = [text(W / 2, 18, title, 14, tone, weight=700)]
        for sign in (-1, 1):
            b.append(poly([P(sign * wall, 0), P(sign * SO_BORE_D / 2, 0), P(sign * SO_BORE_D / 2, top - deep), P(sign * hole / 2, top - deep),
                           P(sign * hole / 2, top), P(sign * wall, top)], fill=MOUNT_FILL, stroke='#5f6770', width=1.2))
            b.append(box(*P(sign * 1.5, top - L + lift), *P(sign * D / 2, top + lift), fill=BRASS, stroke='#8a6415', width=1.2))
        b.append(line([P(-wall - 1.4, top), P(wall + 1.4, top)], ACCENT, 1.5, ' stroke-dasharray="5 4"'))
        b.append(text(W / 2, H - 14, 'mount', 12, MUTED))
        if iron:
            tip = P(0, top + lift + .1)
            b.append(poly([(tip[0] - 22, tip[1]), (tip[0] + 22, tip[1]), (tip[0] + 14, tip[1] - 34), (tip[0] - 14, tip[1] - 34)], fill='#4a525a'))
            b.append(arrow(tip[0] + 48, tip[1] - 24, tip[0] + 48, tip[1] + 26, RISK, 3.5, 11))
        if mark:
            b.append(text(W - 26, 70, mark, 30, tone, weight=700))
        return svg(W, H, ''.join(b), title), caption

    return [panel('인두로 수직으로', 2.6, INK, '', f'① 인서트(Ø{D:g} × {L:g})를 구멍(Ø{hole:g} × 깊이 {deep:g})에 세우고 인두로 천천히 누른다.', iron=True),
            panel('윗면이 같으면 끝', 0, '#2a7849', '✓', '② 점선까지만 누른다. 식을 때까지 누르고 있는다.'),
            panel('튀어나오면 안 됨', .9, RISK, '✕', '③ 윗면보다 나오면 plate가 뜬다. 다시 데워 더 누른다.')]


# ------------------------------------------------------------------ seam: three half-laps
SEAM_ORDER = (('FRONT', '① 앞'), ('REAR', '② 뒤'), ('MID', '③ 가운데'))     # the order the screws are tightened in


def seam_overview():
    """The whole seam from above: the three tabs of plate L in the pockets of plate R and the order of the screws."""
    x0, x1, y0, y1, S = 113.0, 166.0, seam_v5.PLATE_FRONT_Y, seam_v5.PLATE_REAR_Y, 4.2
    left, right = '#cfe3e6', '#e6e2d8'

    def P(x, y):
        return 12 + (x - x0) * S, 44 + (y1 - y) * S

    line_l = [(x - seam_v5.SPLIT_GAP / 2, min(max(y, y0), y1)) for x, y in seam_v5.SPLIT_LINE]
    line_r = [(x + seam_v5.SPLIT_GAP / 2, min(max(y, y0), y1)) for x, y in seam_v5.SPLIT_LINE]
    b = [text(12, 16, '이음 3곳과 조이는 순서', 14, INK, 'start', 700),
         poly([P(x0, y0), *[P(*q) for q in line_l], P(x0, y1)], fill=left, stroke=ACCENT, width=1.4),
         poly([P(x1, y0), *[P(*q) for q in line_r], P(x1, y1)], fill=right, stroke='#8b8372', width=1.4)]
    front = seam_v5.PRODUCTION
    laps = {'FRONT': (*seam_v5.outlines(front), front.screw), **{n: (lap.tab, lap.pocket, lap.screw) for n, lap in seam_v5.LAPS.items()}}
    for name, label in SEAM_ORDER:
        tab, pocket, (sx, sy) = laps[name]
        b.append(poly([P(*q) for q in pocket], fill='#ffffff', stroke='#8b8372', width=1.2))
        b.append(poly([P(*q) for q in tab], fill=left, stroke=ACCENT, width=1.2))
        cx, cy = P(sx, sy)
        edge = P(max(x for x, _ in pocket), sy)[0]
        b.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{seam_v5.SCREW_HEAD_D / 2 * S:.1f}" fill="#4a525a"/>')
        b.append(text(edge + 8, cy, label, 16, RISK, 'start', 700))
    b.append(text(*P(121.5, 60), '왼쪽', 14, ACCENT, weight=700) + text(*P(154, 62), '오른쪽', 14, '#6b6353', weight=700))
    b.append(text(P((x0 + x1) / 2, 0)[0], 34, '↑ 케이스 뒤쪽', 12, MUTED))
    return svg(24 + (x1 - x0) * S, 56 + (y1 - y0) * S, ''.join(b), '이음 3곳을 위에서 본 모습과 조이는 순서')


def seam_panels(ctx):
    m = seam_v5.PRODUCTION
    tab, pocket = seam_v5.outlines(m)
    top, bottom, (sx, sy) = seam_v5.PLATE_TOP_Z, seam_v5.PLATE_BOTTOM_Z, m.screw
    X0, X1, S = 128.0, 154.0, 17.0
    LEFT, RIGHT = '#cfe3e6', '#e6e2d8'
    W = (X1 - X0) * S
    out = [(seam_overview(), '이음은 세 곳이다. 왼쪽 plate의 탭 3개가 오른쪽 plate의 포켓에 얹힌다. 숫자 순서로 조인다.')]

    # ① drop the tab in from above (section through the screw)
    def section(lift, screw, title, extra):
        def P(x, z):
            return (x - X0) * S, 236 - (z - 6) * S

        b = [text(12, 18, title, 14, INK, 'start', 700)]
        floor = top - m.tab_T
        nut_top = bottom + m.nut_D
        half = m.nut_AF / 2
        x_seam, x_end = seam_v5.R_EDGE_X, pocket[1][0]
        b.append(poly([P(x_seam, bottom), P(sx - half, bottom), P(sx - half, nut_top), P(sx - 1.2, nut_top), P(sx - 1.2, floor), P(x_seam, floor)],
                      fill=RIGHT, stroke='#8b8372', width=1.4))
        b.append(poly([P(sx + half, bottom), P(X1, bottom), P(X1, top), P(x_end, top), P(x_end, floor), P(sx + 1.2, floor), P(sx + 1.2, nut_top), P(sx + half, nut_top)],
                      fill=RIGHT, stroke='#8b8372', width=1.4))
        z = lambda v: v + lift
        cb = top - m.cb_D
        b.append(poly([P(X0, z(bottom)), P(seam_v5.L_EDGE_X, z(bottom)), P(seam_v5.L_EDGE_X, z(floor)), P(sx - 1.2, z(floor)), P(sx - 1.2, z(cb)),
                       P(sx - 2.2, z(cb)), P(sx - 2.2, z(top)), P(X0, z(top))], fill=LEFT, stroke=ACCENT, width=1.4))
        b.append(poly([P(sx + 1.2, z(floor)), P(tab[1][0], z(floor)), P(tab[1][0], z(top)), P(sx + 2.2, z(top)), P(sx + 2.2, z(cb)), P(sx + 1.2, z(cb))],
                      fill=LEFT, stroke=ACCENT, width=1.4))
        b.append(box(*P(sx - seam_v5.REF_NUT_AF / 2, nut_top - seam_v5.NUT_H), *P(sx + seam_v5.REF_NUT_AF / 2, nut_top), fill=STEEL, stroke='#4a525a', width=1.2))
        if screw:
            b.append(box(*P(sx - 1, cb - seam_v5.SCREW_L), *P(sx + 1, cb), fill='#4a525a'))
            b.append(box(*P(sx - seam_v5.SCREW_HEAD_D / 2, cb), *P(sx + seam_v5.SCREW_HEAD_D / 2, cb + seam_v5.SCREW_HEAD_H), fill='#4a525a'))
        b.append(text(P(X0 + 3.4, 0)[0], P(0, z(10.5))[1], '왼쪽 plate', 13, ACCENT, weight=700))
        b.append(text(P(X1 - 3.2, 0)[0], P(0, 10.5)[1], '오른쪽', 13, '#6b6353', weight=700))
        return svg(W, 252, ''.join(b + extra(P)), title)

    out.append((section(3.6, False, '위에서 내린다', lambda P: [
        arrow(*P(143.8, 16.2), *P(143.8, 13.4), RISK, 3.5, 11),
        text(P(sx, 0)[0], P(0, 7.0)[1], '너트를 먼저 눌러 끼운다', 13, RISK, weight=700)]),
        '너트를 끼운 오른쪽 plate 위로 왼쪽 plate의 탭을 내린다(앞 이음을 옆에서 자른 모습). 세 곳이 함께 앉는다.'))
    out.append((section(0, True, f'M2×{seam_v5.SCREW_L:g}으로 조인다', lambda P: [
        text(P(sx + 2.8, 0)[0], P(0, bottom + m.nut_D + .65)[1], f'너트 위 살 {m.floor - m.nut_D:.1f}', 13, RISK, 'start', 700),
        text(P(sx, 0)[0], P(0, 14.0)[1], '나사머리는 윗면 아래', 13, INK, weight=600)]),
        f'M2×{seam_v5.SCREW_L:g}을 가볍게 조인다. 너트 위 살이 {m.floor - m.nut_D:.1f} mm뿐이다.'))

    # ③ plan: the hook only passes from above
    def Q(x, y):
        return (x - X0) * S, 30 + (15.0 - y) * S

    b = [text(12, 16, '위에서 본 모습', 14, INK, 'start', 700),
         box(*Q(X0, 15), *Q(seam_v5.L_EDGE_X, 1), fill=LEFT, stroke=ACCENT, width=1.4),
         box(*Q(seam_v5.R_EDGE_X, 15), *Q(X1, 1), fill=RIGHT, stroke='#8b8372', width=1.4),
         poly([Q(*q) for q in pocket], fill='#ffffff', stroke='#8b8372', width=1.4),
         poly([Q(*q) for q in tab], fill=LEFT, stroke=ACCENT, width=1.4)]
    cx, cy = Q(sx, sy)
    b.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{seam_v5.SCREW_HEAD_D / 2 * S:.1f}" fill="#4a525a"/>' + text(cx, cy, f'M2×{seam_v5.SCREW_L:g}', 13, '#ffffff', weight=700))
    hx, hy = Q((seam_v5.NECK_END_X + seam_v5.TAB_END_X) / 2, seam_v5.TAB_Y[1] + seam_v5.HOOK_Y / 2)
    b.append(text(hx, hy, '턱', 14, RISK, weight=700))
    b.append(text(Q(X1 - .4, 0)[0], Q(0, 13.9)[1], '이 턱 때문에 옆으로는', 12, RISK, 'end', 600) + text(Q(X1 - .4, 0)[0], Q(0, 13.1)[1], '들어가지 않는다', 12, RISK, 'end', 600))
    out.append((svg(W, 30 + 14 * S + 10, ''.join(b), '앞 이음을 위에서 본 모습'), f'앞 이음. 탭 끝의 턱이 좌우로 벌어지는 것을 막는다. 둘레 틈은 {m.fit:g} mm로 가장 작아서 여기가 자리를 정한다.'))
    return out


# ------------------------------------------------------------------ rear rest block
def rear_rest_panels(ctx):
    v = ctx.params
    rest, boss = ctx.bodies['REAR_REST_1_V5']['bbox'], ctx.bodies['REF_PSD_REAR_BOSS_1']['bbox']
    y0, y1 = rest['min'][1], rest['max'][1]
    top, under = v['plate_top_Z'], v['plate_top_Z'] - v['TBD_plate_T']
    seat = under - v['split_flange_H']
    base, gap = rest['min'][2], v['v5_rear_rest_gap']
    flange = y1 - v['split_flange_W']
    notch = seat + v['v5_rear_rest_tenon_H'] + v['v5_rear_rest_fit_Z']
    S = 17.0
    Y0, Y1 = y0 - 7.5, y1 + 4.0
    W = (Y1 - Y0) * S

    def draw(title, lift, drop, seated, extra):
        def P(y, z):
            return (y - Y0) * S, 356 - (z + 3) * S

        z = lambda q: q + lift
        b = [text(12, 18, title, 14, INK, 'start', 700)]
        b.append(poly([P(Y0, z(under)), P(flange, z(under)), P(flange, z(notch)), P(y1, z(notch)), P(y1, z(top)), P(Y0, z(top))], fill=PLATE, stroke=PLATE_EDGE, width=1.5))
        b.append(text(P(Y0 + 3.4, 0)[0], P(0, z((under + top) / 2))[1], 'plate', 13, MUTED, weight=700))
        k = lambda q: q + lift - drop
        lip = y0 + v['v5_rear_rest_lip_W']
        b.append(poly([P(y0, k(base)), P(y1, k(base)), P(y1, k(seat + v['v5_rear_rest_tenon_H'])), P(lip, k(seat + v['v5_rear_rest_tenon_H'])), P(lip, k(seat + v['v5_rear_rest_lip_H'])),
                       P(y0, k(seat + v['v5_rear_rest_lip_H']))], fill=NEW, stroke='#b0723a', width=1.5))
        b.append(text(P((y0 + y1) / 2, 0)[0], P(0, k((base + seat) / 2))[1], '블록', 14, '#7a4513', weight=700))
        if seated:
            b.append(box(*P(y0, k(base)), *P(y1, k(base) - gap), fill=ACCENT))
        b.append(box(*P(boss['min'][1], 0 if seated else -.6), *P(Y1, -3), fill=CASE_FILL, stroke=MUTED, width=1.2))
        b.append(box(*P(boss['max'][1], z(9) if seated else 2), *P(Y1, -3), fill=CASE_FILL, stroke=MUTED, width=1.2))
        return svg(W, 364, ''.join(b + extra(P)), title)

    one = draw('블록을 plate 홈에 먼저', 2.8, 2.6, False, lambda P: [
        arrow(P(y0 - 1.2, 0)[0], P(0, 2.4)[1], P(y0 - 1.2, 0)[0], P(0, 7.2)[1], RISK, 3.5, 11),
        text(P(y0 - 1.8, 0)[0], P(0, 4.6)[1], '홈 끝까지', 13, RISK, 'end', 700)])
    two = draw('패드로 케이스 보스에 붙인다', 0, 0, True, lambda P: [
        text(P(y0 - .5, 0)[0], P(0, gap / 2)[1], f'패드 {gap:g}', 13, ACCENT, 'end', 700),
        text(P(y0 - .5, 0)[0], P(0, -1.6)[1], '케이스 보스', 13, MUTED, 'end', 600)])
    return [(one, '① 케이스 밖에서 블록 3개를 plate 뒤쪽 밑면 홈에 끼운다(옆에서 자른 모습).'),
            (two, f'② 틈을 재어 패드를 고른다(설계 {gap:g} mm). 케이스 나사를 조인 뒤 패드로 붙이고, 블록은 케이스에 남긴다.')]


# ------------------------------------------------------------------ plate, insert and cover stack at an SO seat
def so_stack(ctx):
    v = ctx.params
    top, under = v['plate_top_Z'], v['plate_top_Z'] - v['TBD_plate_T']
    cb, cover = top - v['TBD_so_cb_D'], v['v5_cover_top_Z']
    S, W, half = 17.0, 470, 8.0

    def P(x, z):
        return 170 + x * S, 28 + (cover - z) * S

    b = []
    r_hole, r_cb = (v['TBD_so_screw_D'] + v['TBD_so_clr']) / 2, v['TBD_so_head_D'] / 2
    r_ins, deep = v['v5_so_insert_hole_D'] / 2, v['v5_so_insert_hole_depth']
    boss, pocket = v['TBD_cover_boss_D'] / 2, (v['TBD_magnet_D'] + .2) / 2
    boss_z, pocket_top = top - v['TBD_cover_boss_H'], hw.MAGNET_Z + v['TBD_magnet_T']
    for g in (-1, 1):
        b.append(poly([P(g * half, 0), P(g * SO_BORE_D / 2, 0), P(g * SO_BORE_D / 2, under - deep), P(g * r_ins, under - deep), P(g * r_ins, under), P(g * half, under)],
                      fill=MOUNT_FILL, stroke='#5f6770', width=1.3))
        b.append(box(*P(g * 1.5, under - v['v5_so_insert_H']), *P(g * r_ins, under), fill=BRASS, stroke='#8a6415', width=1))
        b.append(poly([P(g * half, under), P(g * r_hole, under), P(g * r_hole, cb), P(g * r_cb, cb), P(g * r_cb, top), P(g * half, top)], fill=PLATE, stroke=PLATE_EDGE, width=1.4))
    b.append(poly([P(-half, cover), P(half, cover), P(half, top), P(boss, top), P(boss, boss_z), P(pocket, boss_z), P(pocket, pocket_top), P(-pocket, pocket_top),
                   P(-pocket, boss_z), P(-boss, boss_z), P(-boss, top), P(-half, top)], fill='#cfe0f3', stroke='#3f7fd0', width=1.4))
    b.append(box(*P(-v['TBD_magnet_D'] / 2, hw.MAGNET_Z), *P(v['TBD_magnet_D'] / 2, pocket_top), fill=STEEL, stroke='#4a525a', width=1))
    b.append(box(*P(-1.5, hw.M3_SEAT_Z - hw.M3_L), *P(1.5, hw.M3_SEAT_Z), fill='#2a2f35'))
    b.append(box(*P(-hw.M3_HEAD_R, hw.M3_SEAT_Z), *P(hw.M3_HEAD_R, hw.M3_SEAT_Z + hw.M3_HEAD_H), fill='#2a2f35'))
    marks = [(cover - 2.5, 5, '커버', '#2d62a8'), ((hw.MAGNET_Z + pocket_top) / 2, 1.5, '자석(커버에 붙임)', INK), (hw.M3_SEAT_Z + .8, hw.M3_HEAD_R, 'M3×10 머리', INK),
             (under + .7, 5, 'plate', MUTED), (under - v['v5_so_insert_H'] / 2, r_ins, 'M3 인서트', '#8a6415'), (1.4, 5, 'mount', MUTED)]
    for z, x, label, color in marks:
        px, py = P(x, z)
        b.append(line([(px, py), (P(half, 0)[0] + 14, py)], color, 1.2) + f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2.6" fill="{color}"/>')
        b.append(text(P(half, 0)[0] + 20, py, label, 14, color, 'start', 700))
    H = P(0, hw.M3_SEAT_Z - hw.M3_L)[1] + 22
    return svg(W, H, ''.join(b), 'SO 자리의 단면: 커버, 자석, 나사, plate, 인서트, mount')


# ------------------------------------------------------------------ switch direction
def switch_direction():
    S, W, H = 13.0, 560, 270

    def P(x, y):
        return 150 + x * S, 142 - y * S

    b = [box(*P(-8.25, 8.25), *P(8.25, -8.25), fill=PLATE, stroke=PLATE_EDGE, width=1.5), box(*P(-7, 7), *P(7, -7), fill='#efe9d6', stroke='#a99c74', width=1.5)]
    for x, r in MX_GUIDES:
        cx, cy = P(x, 0)
        b.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * S:.1f}" fill="#cfc6a6" stroke="#a99c74"/>')
    w, d = MX_CONTACT_SIZE
    for x, y in MX_CONTACTS:
        b.append(box(*P(x - w / 2 - .2, y + d / 2 + .3), *P(x + w / 2 + .2, y - d / 2 - .3), fill=RISK))
    b.append(text(*P(0, 9.6), '↑ 케이스 뒤쪽', 14, ACCENT, weight=700))
    b.append(text(*P(0, -9.4), '앞쪽(손목 쪽)', 13, MUTED))
    px, py = P(*MX_CONTACTS[1])
    b.append(line([(px + 12, py), (290, py)], RISK, 1.5) + text(298, py, '금속 핀 2개가 뒤쪽', 15, RISK, 'start', 700))
    cx, cy = P(MX_GUIDES[2][0], 0)
    b.append(line([(cx + 12, cy), (290, cy)], '#8b7d50', 1.5) + text(298, cy, '플라스틱 다리', 14, '#6b5f3a', 'start', 600))
    b.append(text(298, cy + 22, '1번·23번만 하나씩 자른다', 13, MUTED, 'start'))
    return svg(W, H, ''.join(b), '스위치 방향: 금속 핀 두 개가 케이스 뒤쪽')


# ------------------------------------------------------------------ build
def build(out, ctx):
    """Write every diagram to OUT/img/diagrams and return {id: [{path, caption, width, height, wide}]}."""
    keys, pins, role = load(ctx)
    folder = out / 'img' / 'diagrams'
    folder.mkdir(parents=True, exist_ok=True)
    snap, rest = snap_panels(), rear_rest_panels(ctx)
    import trial_figs              # it draws with the helpers of this module
    groups = {
        'magnet-polarity': magnet_panels(),
        'case-map': [(case_map(ctx), 'mount 4개의 자리(위에서 봄). 빨간 점이 케이스 나사, 노란 점이 인서트다.')],
        'insert': insert_panels(ctx),
        'seam': seam_panels(ctx),
        'rear-rest': rest,
        'rear-pad': [(rest[1][0], '패드로 케이스 보스에 붙인 모습(옆에서 자름). plate를 들어내면 블록은 케이스에 남는다.')],
        'so-stack': [(so_stack(ctx), 'SO 자리를 자른 모습. M3×10이 plate를 지나 mount의 인서트에 걸리고, 커버 자석이 나사머리에 붙는다.')],
        'switch': [(switch_direction(), '스위치 방향(위에서 비쳐 본 모습). 46개 모두 금속 핀이 케이스 뒤쪽을 향한다.')],
        'snap-in': snap[:3],
        'snap-out': snap[3:],
        'wiring-map': [(wiring_map(ctx, keys, pins, role),
                        '아랫면 배선 지도(모듈을 뒤집은 상태). 같은 색 키를 한 행 선으로, 같은 C 번호를 한 열 선으로 잇는다.')],
        'pinmap': [(pinmap('solder', role), '납땜면(plate 쪽) — 전선을 붙이는 면. 패드 5–12번 양쪽 16곳만 쓴다.'),
                   (pinmap('component', role), '부품면(케이스 바닥 쪽) — 브래킷에 끼운 뒤 보이는 면. RST를 GND에 두 번 대면 기록 모드.')],
        'diode': [(diode(), '다이오드는 검은 띠가 행 선 쪽(펌웨어 COL2ROW).')],
        'test-grid': [(test_grid(keys, pins), '키를 하나씩 눌러 표의 칸을 지운다. 빈 칸(빗금)은 키가 없는 자리.')],
        'keycaps': [(keycap_map(keys), '폭이 다른 키캡 3개의 자리(위에서 봄).')],
        **trial_figs.groups(),
    }
    result = {}
    for gid, panels in groups.items():
        items = []
        for i, (content, caption) in enumerate(panels, 1):
            name = f'{gid}-{i}.svg' if len(panels) > 1 else f'{gid}.svg'
            (folder / name).write_text(content, encoding='utf-8', newline='\n')
            head = content.split('>', 1)[0]
            w = float(head.split('width="')[1].split('"')[0])
            h = float(head.split('height="')[1].split('"')[0])
            items.append(dict(path=f'img/diagrams/{name}', caption=caption, width=round(w), height=round(h),
                              wide=gid in ('case-map', 'wiring-map', 'test-grid', 'keycaps', 'snap-out')))
        result[gid] = items
    for p in folder.glob('*.svg'):
        if not any(p.name == Path(item['path']).name for items in result.values() for item in items):
            p.unlink()
    return result
