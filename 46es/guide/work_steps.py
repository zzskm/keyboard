"""Work steps of the assembly guide: the order rules and the counts.

The steps live in guide_v5.json (the section of type "assembly"), the parts and what each part is fixed to in
assembly_v5.json ("attach"). A step says which parts it uses for the first time ("adds"), which earlier parts it puts in
place again ("moves"), which earlier parts are not on the bench ("away") and which parts leave the case in one piece at
its end ("lift_out").

The plate is screwed into the case twice. The first time it is bare: the case carries it while the switches are pressed
in. Then the M3 screws come out, the module is lifted out and wired, and the same screws fix it for good. The rules name
these moments FIXED, OUT and FINAL. problems() finds an order nobody can build, such as switches before FIXED or
wiring before OUT; build_guide.py and tools/check_repository.py stop on it.
"""
import fnmatch

CLAMP = 'm3-upper'                                  # the screws between plate and case
PLATES = ('PLATE_L_SPLIT_V1', 'PLATE_R_SPLIT_V1')
FIXED, OUT, FINAL = '@fixed', '@out', '@final'      # the steps of the first fixing, the lift-out and the last fixing
MOMENTS = {FIXED: 'the plate is first screwed into the case', OUT: 'the module is lifted out of the case',
           FINAL: 'the last fixing in the case'}
UNDER_PLATE = ('CTRL_BRACKET_SPLIT_V1', 'm2-nuts-bracket', 'm2-bracket', 'controller', 'diodes', 'matrix-wires')
UNDERSIDE_WORK = 'the underside of the plate cannot be reached while the plate is screwed into the case'
# (earlier, later, reason): `earlier` is used in an earlier step than `later`. PLACED_LATER parts are prepared early and
# put in place in a later step; for them the later step counts.
PLACED_LATER = ('magnets-cover', 'COVER_L_DRAFT_TBD', 'COVER_T_DRAFT_TBD', 'COVER_R_DRAFT_TBD')
ORDER = (
    ('inserts', 'case-screws', 'the inserts are heat-set outside the case'),
    ('case-screws', FIXED, 'the case screws are under the plate'),
    ('REAR_REST_1_V5', FIXED, 'the rest blocks carry the rear edge of the plate'),
    ('m2-nut-seam', FIXED, 'the seam nuts are under the plate'),
    ('m2-seam', FIXED, 'the three seam screws join the halves before the case holds them'),
    (FIXED, 'switches', 'the case carries the seam while the switches are pressed in'),
    ('switches', OUT, 'every switch goes in while the case carries the plate'),
    *((OUT, pid, UNDERSIDE_WORK) for pid in UNDER_PLATE),
    *((pid, FINAL, UNDERSIDE_WORK) for pid in UNDER_PLATE),
    *((FINAL, pid, 'the covers hold on to the M3 heads') for pid in PLACED_LATER),
)
# Steps between two others: (step id, after the part is fixed or the moment, before the next one, reason). `press` may be
# the step that ends with the lift-out: the seam is pressed first, while the case still carries it.
GATES = (
    ('trial', 'housing', FIXED, 'the mounts are lined up with the plate before it is fixed'),
    ('press', 'switches', 'diodes', 'gluing the seam is decided before the wiring'),
    ('test', 'controller', FINAL, 'the electrical test comes after the wiring and before the last fixing'),
    ('test', 'matrix-wires', FINAL, 'the electrical test comes after the wiring and before the last fixing'),
)
CASE_PARTS = ('housing',)


def section(spec):
    return next(s for s in spec['sections'] if s['type'] == 'assembly')


def flatten(spec):
    """Steps in order, each with its number `n` and phase title."""
    steps = [dict(step, phase=phase['title']) for phase in section(spec)['phases'] for step in phase['steps']]
    for n, step in enumerate(steps, 1):
        step['n'] = n
    return steps


def visible(steps, index, printed=()):
    """Parts shown at a step: everything used so far, less what is set aside. The prep step lays out the printed parts."""
    step = steps[index]
    if step.get('kind') == 'prep':
        return list(printed)
    seen = [p for s in steps[:index + 1] for p in s.get('adds', [])]
    return [p for p in seen if p not in set(step.get('away', []))]


def expand(patterns, names, groups):
    out = []
    for pattern in patterns:
        if pattern.startswith('@'):
            out += expand(groups[pattern[1:]], names, groups)
        else:
            out += [n for n in names if fnmatch.fnmatchcase(n, pattern)]
    return list(dict.fromkeys(out))


def counts(spec, config, names, n_keys):
    """Physical pieces per part ID, from the CAD body names (0 for parts that are not counted, such as the wires)."""
    parts = next(s for s in spec['sections'] if s['type'] == 'parts')
    bodies = {p['bodies'][0]: p['bodies'] for p in parts['printed'] if p['bodies'][0] not in config['exclude_from_scene']}
    bodies.update(config['hardware_bodies'])
    bodies.update({r['id']: r['bodies'] for r in config['references']})
    bodies.update({p: [] for p in config['procedural_parts']})
    result = {}
    for pid, patterns in bodies.items():
        if pid in config['non_countable_parts']:
            result[pid] = 0
        elif pid in config['single_unit_parts']:
            result[pid] = 1
        elif pid in config['per_key_parts']:
            result[pid] = n_keys
        else:
            result[pid] = len(expand(patterns, names, spec['groups']))
    return result


def problems(steps, config, quantity, total):
    """Everything wrong with the step order and the counts, as sentences (empty = fine)."""
    found = []
    first, fixed = {}, {}
    ids = [s['id'] for s in steps]
    if len(ids) != len(set(ids)):
        found.append('duplicate step id')
    for i, step in enumerate(steps):
        for pid in step.get('adds', []):
            if pid not in quantity:
                found.append(f"{step['id']}: unknown part {pid}")
            if pid in first:
                found.append(f"{step['id']}: {pid} was already used in {steps[first[pid]]['id']}")
            first[pid] = fixed[pid] = i
        for key in ('moves', 'away'):
            for pid in step.get(key, []):
                if pid not in first:
                    found.append(f"{step['id']}: {key} {pid} before any step uses it")
        for pid in step.get('moves', []):
            fixed[pid] = i
        both = set(step.get('away', [])) & {*step.get('adds', []), *step.get('moves', []), *step.get('highlight', [])}
        if both:
            found.append(f"{step['id']}: set aside and used at once: {sorted(both)}")
        shown = set(visible(steps, i, quantity))
        lost = set(step.get('highlight', [])) - shown
        if lost:
            found.append(f"{step['id']}: highlights parts that are not there: {sorted(lost)}")
        in_case = any(p in shown for p in CASE_PARTS)
        if step.get('kind') != 'prep' and in_case != (step.get('place') == '케이스'):
            found.append(f"{step['id']}: place is {step.get('place')} but the case is {'shown' if in_case else 'not shown'}")
    unused = set(quantity) - set(first)
    if unused:
        found.append(f'no step uses {sorted(unused)}')
    got = sum(quantity.get(p, 0) for p in first)
    if got != total:
        found.append(f'the steps use {got} pieces, expected {total}')
    # every host is there, and not set aside, at the step that fixes the part for the last time
    for pid, i in fixed.items():
        shown = set(visible(steps, i, quantity))
        for host in config['attach'].get(pid, []):
            if host not in shown:
                when = f"first used in {steps[first[host]]['id']}" if host in first else 'never used'
                found.append(f"{steps[i]['id']}: {pid} is fixed to {host}, which is not there ({when})")
    loose = set(quantity) - set(config['attach']) - {'housing', 'PLATE_L_SPLIT_V1', 'PLATE_R_SPLIT_V1'}
    if loose:
        found.append(f'attach says nothing about {sorted(loose)}')
    moments, wrong = case_moments(steps, config)
    found += wrong
    when = {**first, **moments}
    for earlier, later, reason in ORDER:
        if earlier in when and later in when and not when[earlier] < (fixed if later in PLACED_LATER else when)[later]:
            found.append(f'{MOMENTS.get(earlier, earlier)} must come before {MOMENTS.get(later, later)}: {reason}')
    if FIXED in moments and fixed.get('case-screws', -1) > moments[FIXED]:
        found.append(f"{steps[fixed['case-screws']]['id']}: the case screws are turned under a fixed plate")
    for sid, after, before, reason in GATES:
        if sid not in ids:
            found.append(f'step {sid} is missing: {reason}')
        elif after in when and before in when and not last_before(steps, after, when[before]) < ids.index(sid) < when[before]:
            found.append(f'step {sid} is out of place: {reason}')
    if 'press' in ids and OUT in moments and ids.index('press') > moments[OUT]:
        found.append('step press is out of place: the seam is pressed while the case carries it')
    return found


def on_plate(config, parts):
    """Those of `parts` that hang on the plate, directly or through another part, and so leave the case with it."""
    found = {p for p in parts if p in PLATES}
    while True:
        more = {p for p in parts if p not in found and found & set(config['attach'].get(p, []))}
        if not more:
            return found
        found |= more


def case_moments(steps, config):
    """({FIXED, OUT, FINAL: step index}, what is wrong with them): fixed, lifted out in one piece, fixed again."""
    fixings = [i for i, s in enumerate(steps) if CLAMP in s.get('adds', []) or CLAMP in s.get('moves', [])]
    lifts = [i for i, s in enumerate(steps) if s.get('lift_out')]
    if len(fixings) != 2 or len(lifts) != 1:
        return {}, [f'the plate must be fixed in the case twice and lifted out once, not {len(fixings)} and {len(lifts)} times']
    (start, final), out = fixings, lifts[0]
    found = []
    if not start < out < final:
        found.append('the module must be lifted out between the first and the last fixing')
    for i, step in enumerate(steps):
        shown = set(visible(steps, i))
        if start <= i <= out and not {CLAMP, *PLATES, *CASE_PARTS} <= shown:
            found.append(f"{step['id']}: the plate is screwed into the case, but not all of plate, case and M3 screws are there")
        if out < i < final and shown & {CLAMP, *CASE_PARTS}:
            found.append(f"{step['id']}: the module is out of the case, but the case or its M3 screws are there")
    leaving, hanging = set(steps[out]['lift_out']), on_plate(config, visible(steps, out))
    if leaving != hanging:
        found.append(f"{steps[out]['id']}: the lift-out must take all that hangs on the plate and nothing else: {sorted(leaving ^ hanging)}")
    return {FIXED: start, OUT: out, FINAL: final}, found


def last_before(steps, pid, end):
    """Last step before step `end` that works on `pid`."""
    hits = [i for i, s in enumerate(steps[:end]) if pid in s.get('adds', []) or pid in s.get('moves', [])]
    return hits[-1] if hits else len(steps)


def group_problems(config):
    """The overview motion follows the same order: a group never lands before the groups its parts are fixed to."""
    index = {pid: i for i, group in enumerate(config['steps']) for pid in group['parts']}
    found = []
    for pid, hosts in config['attach'].items():
        late = [h for h in hosts if index[h] > index[pid]]
        if late:
            found.append(f"overview group {config['steps'][index[pid]]['code']}: {pid} lands before {late}")
    lifts = [i for i, group in enumerate(config['steps']) if group.get('lift_out')]
    if len(lifts) != 1:
        return found + ['overview: exactly one group starts by lifting the module out of the case']
    # one group is one scene: the module comes out at the start of the lift-out group and is fixed again at its end
    index.update({FIXED: index[CLAMP], OUT: lifts[0] - .5, FINAL: lifts[0] + .5})
    for earlier, later, reason in ORDER:
        together = index[earlier] == index[later] and (earlier, later) == (FIXED, 'switches')     # needs its own scene
        if index[earlier] > index[later] or together:
            found.append(f'overview: {MOMENTS.get(earlier, earlier)} must come before {MOMENTS.get(later, later)}: {reason}')
    return found
