"""Work steps of the assembly guide: the order rules and the counts.

The steps live in guide_v5.json (the section of type "assembly"), the parts and what each part is fixed to in
assembly_v5.json ("attach"). A step says which parts it uses for the first time ("adds"), which earlier parts it puts in
place again ("moves") and which earlier parts are not on the bench ("away"). problems() finds an order nobody can build,
such as diodes before switches or the plate screwed into the case before it is wired; build_guide.py and
tools/check_repository.py stop on it.
"""
import fnmatch

UNDERSIDE_WORK = 'soldering under the plate cannot be reached once the plate is screwed into the case'
# (earlier, later, reason): `earlier` is used in an earlier step than `later`. PLACED_LATER parts are prepared early and
# put in place in a later step; for them the later step counts.
PLACED_LATER = ('magnets-cover',)
ORDER = (
    ('switches', 'm3-upper', UNDERSIDE_WORK),
    ('diodes', 'm3-upper', UNDERSIDE_WORK),
    ('matrix-wires', 'm3-upper', UNDERSIDE_WORK),
    ('m2-bracket', 'm3-upper', UNDERSIDE_WORK),
    ('m2-plate', 'm3-upper', 'the spine nuts are under the plate'),
    ('m2-5', 'm2-plate', 'the tab drops in from above, so the seam closes before the spine holds both halves'),
    ('m2-plate', 'diodes', 'the halves cannot be parted once wires cross the seam'),
    ('inserts', 'case-screws', 'the inserts are heat-set outside the case'),
    ('case-screws', 'm3-upper', 'the case screws are under the plate'),
    ('m3-upper', 'magnets-cover', 'the cover magnets hold on to the M3 heads'),
)
# Steps that must lie strictly between two others: (step id, after the part is fixed, before the part is fixed, reason)
GATES = (
    ('test', 'controller', 'm3-upper', 'the electrical test comes after the wiring and before the case'),
    ('press', 'switches', 'diodes', 'gluing the seam is decided before the wiring'),
    ('trial', 'housing', 'm3-upper', 'the mounts are lined up with the plate before it is fixed'),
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
    for earlier, later, reason in ORDER:
        if earlier in first and later in first and not first[earlier] < (fixed if later in PLACED_LATER else first)[later]:
            found.append(f'{earlier} must come before {later}: {reason}')
    for sid, after, before, reason in GATES:
        if sid not in ids:
            found.append(f'step {sid} is missing: {reason}')
        elif after in fixed and before in fixed and not last_before(steps, after, before) < ids.index(sid) < fixed[before]:
            found.append(f'step {sid} is out of place: {reason}')
    return found


def last_before(steps, pid, before):
    """Last step that works on `pid` before `before` is fixed."""
    end = max(i for i, s in enumerate(steps) if before in s.get('adds', []) or before in s.get('moves', []))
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
    for earlier, later, reason in ORDER:
        if index[earlier] > index[later]:
            found.append(f'overview: {earlier} must come before {later}: {reason}')
    return found
