"""Numbers and counts quoted in the prose of the current documents, checked against the generators.

  python 46es/tools/doc_facts.py     exit 1 and list the sentences that differ

doc_tables.py writes the measured table cells and check_repository.DESIGN_ROWS reads the 「현행 치수」 table; this file
covers sentences that quoted an old value after a redesign (2026-12-22: coupon count, nut hole, logo depth). A fact
is a pattern with one group and the value that group must show. Every match in the named files must agree and at
least one must exist, so a reworded sentence is noticed instead of silently unchecked. The decision history of
docs/design.md keeps its old values and is not read. Add a row when a sentence repeats a generator constant.
"""
import json
import math
import re
import sys

import cover_pattern_v5
import coupon_v5
import mate_v5
import mounts_v5
import seam_v5
from common import ROOT
from parts_v5 import PARTS

DESIGN, VALIDATION = 'docs/design.md', 'docs/validation.md'
PRINT, MODEL = 'model/print_v5/README.md', 'model/README.md'
HISTORY = '\n## 결정 이력'
NUMBER = r'(\d+(?:\.\d+)?)'
STROKE, RIB = cover_pattern_v5.TEXT_HEIGHT / 4, cover_pattern_v5.TEXT_HEIGHT / 8
TAB_SCALE = coupon_v5.TAB_TEXT['X1_3'][0]
PLATE_T = seam_v5.PLATE_TOP_Z - seam_v5.PLATE_BOTTOM_Z
# Order-2 gate (user decision 2026-12-22): the plate, scaled as the B coupon printed, stays R2_MARGIN under the width of
# the acrylic r2 plates in use in this case. Sizes from the accepted CAD state; the limit is rounded down to 0.01.
BASELINE = json.loads((ROOT / 'inspection/data/seam-v5-baseline.json').read_text(encoding='utf-8'))
R2_W, R2_MARGIN = BASELINE['values']['REF_r2_W'], 0.2
PLATE_W = (BASELINE['bodies']['PLATE_R_SPLIT_V1']['bbox'][1][0] - BASELINE['bodies']['PLATE_L_SPLIT_V1']['bbox'][0][0])
TRIAL_SIZE = {name: [b - a for a, b in zip(*body['bbox'])] for name, body in BASELINE['trials'].items()}
COUPON_L, COUPON_H = TRIAL_SIZE['SW_HOLE_SAMPLE'][0], TRIAL_SIZE['SW_HOLE_SAMPLE'][2]
ORDER1 = [p for p in PARTS if p.order == 'order1']
TRIALS = [p for p in ORDER1 if p.source.name == 'ctrl_trials_v5.sc']
COUPON_LIMIT = math.floor(COUPON_L * (R2_W - R2_MARGIN) / PLATE_W * 100) / 100

# (what, files, pattern, expected value)
FACTS = [
    ('Front mount seam nut hole', (DESIGN,), rf'Front 받침의 Ø{NUMBER} 구멍', 2 * seam_v5.FRONT_PAD_HOLE_R),
    ('seam nut hole', (DESIGN, VALIDATION), rf'여유홀 Ø{NUMBER}', 2 * seam_v5.FRONT_PAD_HOLE_R),
    ('seam nut hole tolerance', (VALIDATION,), rf'Ø{NUMBER} 너트 여유홀', 2 * seam_v5.FRONT_PAD_HOLE_R),
    ('order-1 parts', (PRINT,), r'부품 (\d+)개, 각 1개', len(ORDER1)),
    ('order-1 trial parts', (PRINT,), r'시험 전용은 (\d+)개', len(TRIALS)),
    ('order-1 trial bodies', (MODEL,), r'주문 1 시험편 (\d+)개', len(TRIALS)),
    ('order-1 trial bodies', (VALIDATION,), r'`ctrl_trials_v5\.sc`의 시험편 (\d+)개', len(TRIALS)),
    ('B coupon height with the rear flange piece', (PRINT,), rf'뒤 플랜지까지 높이 {NUMBER}', COUPON_H),
    ('B coupon plate thickness', (PRINT,), rf'MJF 검정, 두께 {NUMBER}, 뒤 플랜지', PLATE_T),
    ('SO4 boss wall', (PRINT,), rf'SO4 {NUMBER} 벽', mate_v5.SO4_WALL),
    ('cover name depth', (PRINT,), rf'음각(?: 깊이 |\(깊이 | ){NUMBER}', cover_pattern_v5.DEPTH),
    ('boss tab name strokes', (PRINT,), rf'로고 음각\(획 {NUMBER}·', STROKE),
    ('boss tab name strokes, larger', (PRINT,), rf'로고 음각\(획 [\d.]+·{NUMBER}\)', TAB_SCALE * STROKE),
    ('cover name rib', (PRINT,), rf'글자 사이 살 {NUMBER}', RIB),
    ('H06 slot centre offset', (DESIGN,), rf'H06 중심은 GH60보다 {NUMBER} 바깥', mounts_v5.CASE_SLOT_DX['H06']),
    ('B coupon length limit for order 2', (DESIGN,), rf'B 쿠폰 길이 ≤ {NUMBER}', COUPON_LIMIT),
    ('B coupon length limit for order 2', (VALIDATION,), rf'B 쿠폰 길이 ≤ {NUMBER}', COUPON_LIMIT),
    ('B coupon length limit for order 2', (PRINT,), rf'B 쿠폰 길이 ≤ {NUMBER}', COUPON_LIMIT),
    ('B coupon length', (PRINT, VALIDATION), rf'공칭 (145\.\d+)', COUPON_L),
]
# Names and counts that must not come back: the seam tab and the insert bosses joined the mate coupon on 2026-12-22.
FORBIDDEN = [((DESIGN, VALIDATION, PRINT, MODEL), r'이음 쿠폰 \d개|이음 쿠폰 L|SEAM_COUPON_L|seam_coupon_L|쿠폰 행 D|시험편 [45]개')]


def current_text(rel):
    text = (ROOT / rel).read_text(encoding='utf-8')
    return text.split(HISTORY, 1)[0] if rel == DESIGN else text


def problems(texts=None):
    texts = texts or {rel: current_text(rel) for rel in (DESIGN, VALIDATION, PRINT, MODEL)}
    found = []
    for what, files, pattern, expected in FACTS:
        shown = [(rel, m) for rel in files for m in re.finditer(pattern, texts[rel])]
        if not shown:
            found.append(f'{what}: no sentence matches in {", ".join(files)} (reworded? update tools/doc_facts.py)')
        found += [f'{rel}: {what}: "{m.group(0)}" but the generator has {expected:g}' for rel, m in shown
                  if abs(float(m.group(1)) - expected) > 0.5 * 10 ** -len(m.group(1).partition('.')[2]) + 1e-9]
    for files, pattern in FORBIDDEN:
        found += [f'{rel}: outdated "{m.group(0)}"' for rel in files for m in re.finditer(pattern, texts[rel])]
    return found


def check():
    found = problems()
    assert not found, 'documents differ from the generators: ' + '; '.join(found)
    return len(FACTS)


if __name__ == '__main__':
    found = problems()
    print('\n'.join(found) or f'{len(FACTS)} document facts match the generators')
    sys.exit(bool(found))
