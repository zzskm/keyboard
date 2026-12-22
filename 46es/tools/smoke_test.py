"""Run the generator's pure-Python geometry without SolidCraft and compare it with the committed records.

Run from any directory: python -B 46es/tools/smoke_test.py
CI runs this beside check_repository.py, so a change to the mount, bracket or cover-window logic that would
change the CAD fails the pull request even though the CAD kernel is not available there.
"""
import copy
import json
import sys
import time

from common import ROOT
import coupon_v5
import ctrl_v5
import mate_v5
from mounts_v5 import profiles, expected_volume
from build_seam_v5 import cover_windows, switch_openings
import seam_v5


def read(rel):
    return json.loads((ROOT / rel).read_text(encoding='utf-8'))


def guide_order_mutations():
    """The guide's step check must reject orders nobody can build, such as the one published until 2026-12."""
    sys.path.insert(0, str(ROOT / 'guide'))
    import work_steps
    spec, config = read('guide/guide_v5.json'), read('guide/assembly_v5.json')
    steps = work_steps.flatten(spec)
    pieces = {p: 1 for group in config['steps'] for p in group['parts']}
    total = len(pieces)
    assert work_steps.problems(steps, config, pieces, total) == [] and work_steps.group_problems(config) == []
    at = {s['id']: i for i, s in enumerate(steps)}

    def swapped(a, b):
        out = copy.deepcopy(steps)
        out[at[a]], out[at[b]] = out[at[b]], out[at[a]]
        return out

    def edited(sid, key, change):
        out = copy.deepcopy(steps)
        out[at[sid]][key] = change(out[at[sid]].get(key, []))
        return out

    def moved(sid, before):
        out = [s for s in steps if s['id'] != sid]
        i = next(i for i, s in enumerate(out) if s['id'] == before)
        return copy.deepcopy(out[:i] + [steps[at[sid]]] + out[i:])

    # wrong order -> what the check must say about it (an order may be wrong in more than one way)
    fixed, out, final = (work_steps.MOMENTS[k] for k in (work_steps.FIXED, work_steps.OUT, work_steps.FINAL))
    broken = {
        'wiring before the switches': (swapped('switch', 'wire'), f'{out} must come before diodes'),
        'the last fixing before the wiring': (moved('module', 'wire'), f'matrix-wires must come before {final}'),
        'the last fixing before the electrical test': (moved('module', 'test'), 'step test is out of place'),
        'switches before the plate is fixed in the case': (moved('switch', 'case-tight'), f'{fixed} must come before switches'),
        'the bracket before the module is lifted out': (moved('bracket', 'press'), f'{out} must come before CTRL_BRACKET_SPLIT_V1'),
        'diodes before the module is lifted out': (moved('wire', 'press'), f'{out} must come before diodes'),
        'wires before the module is lifted out': (moved('wire', 'press'), f'{out} must come before matrix-wires'),
        'the plate in the case before the seam screws': (moved('seam', 'switch'), f'm2-seam must come before {fixed}'),
        'wiring before the seam check': (moved('press', 'mcu'), 'step press is out of place: gluing'),
        'the seam check left out': ([s for s in steps if s['id'] != 'press'], 'step press is missing'),
        'the module never lifted out': (edited('press', 'lift_out', lambda v: []), 'fixed in the case twice and lifted out once'),
        'the switches left behind by the lift-out': (edited('press', 'lift_out', lambda v: [p for p in v if p != 'switches']), 'the lift-out must take all'),
        'the plate fixed only once': (edited('module', 'moves', lambda v: [p for p in v if p != 'm3-upper']), 'fixed in the case twice and lifted out once'),
        'wiring with the case still there': (edited('wire', 'away', lambda v: [p for p in v if p != 'm3-upper']), 'the module is out of the case, but'),
        'the first fixing gone while the switches go in': (edited('switch', 'away', lambda v: v + ['m3-upper']), 'the plate is screwed into the case, but'),
        'covers before the plate is screwed down': (swapped('cover', 'module'), f'{final} must come before COVER_L_DRAFT_TBD'),
        'case screws under a fixed plate': (edited('switch', 'moves', lambda v: v + ['case-screws']), 'the case screws are turned under a fixed plate'),
        'mounts lined up after the first fixing': (swapped('trial', 'case-tight'), 'step trial is out of place'),
        'a part used twice': (edited('cover', 'adds', lambda v: v + ['switches']), 'switches was already used'),
        'a part never used': (edited('keycap', 'adds', lambda v: []), "no step uses ['keycaps']"),
        'work on a part that is set aside': (edited('mcu', 'away', lambda v: v + ['controller']), 'set aside and used at once'),
        'a case step on the bench': (edited('module', 'away', lambda v: v + ['housing']), 'but the case is not shown'),
    }
    for what, (order, reason) in broken.items():
        found = work_steps.problems(order, config, pieces, total)
        assert any(reason in f for f in found), f'the guide step check accepts: {what} ({found})'

    # the overview: (order of the groups, group that starts with the lift-out)
    films = {'the published overview, wired and filled above the case, then fixed': ((0, 1, 3, 4, 2, 5, 6), 'G5-WIRE'),
             'wiring before the plate': ((0, 4, 1, 2, 3, 5, 6), 'G5-WIRE'),
             'the module never lifted out': (range(7), None),
             'the module lifted out before the switches': (range(7), 'G4-SWITCH')}
    for what, (order, lift) in films.items():
        film = copy.deepcopy(config)
        film['steps'] = [dict(film['steps'][i], lift_out=film['steps'][i]['code'] == lift) for i in order]
        assert work_steps.group_problems(film), f'the overview check accepts: {what}'
    return len(broken) + len(films)


def main():
    started = time.perf_counter()
    verification = read('inspection/data/seam-v5-verification.json')
    order1 = {r['body']: r for r in read('inspection/data/seam-v5-trial-print-set.json')}
    order2 = {r['body']: r for r in read('inspection/data/seam-v5-print-set.json')}

    # Mounts: the layered plan volume must equal the one verify_seam_v5 recorded for the committed CAD.
    mounts = profiles()
    for suffix, profile in mounts.items():
        name = profile['mount']
        recorded = verification['mounts'][name]['layered_volume_mm3']
        layered = expected_volume(profile)
        assert abs(layered - recorded) < 0.002, f'{name}: layered volume {layered:.3f} != recorded {recorded}'
        cad = order1[name]['cad_volume_mm3']
        assert abs(cad - layered) / layered < 0.002, f'{name}: order-1 CAD volume {cad} far from the profile {layered:.3f}'

    # Controller bracket (production, order 2) and the snap seats of the mate coupon (order 1): keep-outs and wall checks,
    # volume estimate vs the export records.
    designs = {ctrl_v5.BODY: ctrl_v5.bracket()}
    designs.update({f'{ctrl_v5.TRIAL_BODY}_{seat}': ctrl_v5.bracket(**spec) for seat, spec, _ in ctrl_v5.trial_seats()})
    for design in designs.values():
        ctrl_v5.check(design)
    for body, estimate, record in ((ctrl_v5.BODY, ctrl_v5.expected_volume(), order2),
                                   (mate_v5.BODY, mate_v5.expected_volume(), order1)):
        cad = record[body]['cad_volume_mm3']
        assert abs(cad - estimate) / estimate < 0.015, f'{body}: exported CAD volume {cad} far from the estimate {estimate:.3f}'

    # Front seam: every variant passes its wall rules; the production screw is where the Front mount pad is drilled.
    openings = switch_openings()
    seams = {'production': seam_v5.check(seam_v5.PRODUCTION, openings)}
    seams.update({name: seam_v5.check(variant) for name, variant in seam_v5.VARIANTS.items()})

    # Middle and rear laps: walls, play, and the nut against the tops of the Rear mount below.
    tops = mounts['REAR']['pads']
    laps = {name: seam_v5.check_lap(lap, openings, tops) for name, lap in seam_v5.LAPS.items()}

    # Order-1 coupons put together (and the B coupon on the mounts): no overlap but where a joint is meant to touch.
    fits = coupon_v5.check_fits(coupon_v5.with_params(read('inspection/data/seam-v5-baseline.json')['values']))

    # Cover silhouette window: the generator asserts keycap coverage and the keep-outs itself.
    windows = cover_windows()

    orders = guide_order_mutations()
    print(f'OK: {len(mounts)} mount profiles, {len(designs)} bracket seats, {len(seams)} seam variants, {len(laps)} laps, {len(windows)} cover windows, '
          f'{len(fits["overlap_mm2"])} coupon fits, {orders} wrong guide orders rejected '
          f'({time.perf_counter() - started:.1f} s, no SolidCraft)')


if __name__ == '__main__':
    main()
