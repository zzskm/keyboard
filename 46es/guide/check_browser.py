"""Browser check of the 46es v5 assembly guide: the work steps and the 36 s overview.

  python 46es/guide/check_browser.py --site 46es/guide/out
  GUIDE_URL=http://127.0.0.1:8766/ python 46es/guide/check_browser.py

Verifies:
  1. Overview, live metrics parity (7 groups, 9 layers, 16 BOM cards, 192 pcs, 38 fasteners, CAD verification).
  2. All 36.0 s timeline phases (dims, explode, M3x10 bolts, hold, X-ray, core, seat sim, BOM, CAD report).
  3. 9 layer toggles, SOLO, ALL reset; 2-mode camera; 7 group buttons; the link to the drawings.
  4. 16 work steps: the parts in the 3D view are exactly those of the step, quantities sum to 192, instructions,
     figures and CAD stills are there, the 3D labels neither overlap nor leave the view.
  5. Moving between steps (buttons, keys, links, list), progress kept over a reload, large figures.
     A step opens at the same place by address, reload, back/forward, link and button, with the 3D view on screen.
  6. 6 viewports in both modes without horizontal overflow; every step at phone width.
  7. The movement of a step ends at the same place as with reduced motion.
  8. The three quality levels of the 3D view: chosen by itself or by ?quality=, a picture without shader errors in each,
     no drawing while nothing moves, and the stills when WebGL is lost while the page is open.
  9. A script file that does not arrive (page code, 3D library, step code): asked for once more, then the stills, the
     steps still work and a button loads the page again.
 10. Without WebGL and without JavaScript, and in print, all steps can be read with their stills and figures.
"""
import argparse
import json
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
READY = "document.documentElement.dataset.motionReady === '1'"
VIEWPORTS = (
    ('1920x1080', 1920, 1080),
    ('1440x1100', 1440, 1100),
    ('1280x800', 1280, 800),
    ('1024x768', 1024, 768),
    ('768x1024', 768, 1024),
    ('390x844', 390, 844),
)
VERIFICATION = Path(__file__).resolve().parents[1] / 'inspection/data/assembly-reference-v5-verification.json'
STEPS, PIECES, GROUPS = 16, 192, 7
IMAGES_LOADED = ("(root) => Promise.all(Array.from(document.querySelectorAll(root + ' img')).filter(i => i.getAttribute('src')).map(i => "
                 "{ i.loading = 'eager'; return i.decode().then(() => i.naturalWidth > 0, () => false); }))")
FRAMES = '() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))'
OVERFLOW = 'document.documentElement.scrollWidth > window.innerWidth'
# text or controls of the open card that reach past the card's own box
CARD_OVERFLOW = """() => { const c = document.querySelector('.card.on'); const r = c.getBoundingClientRect();
  return Array.from(c.querySelectorAll('*')).filter(e => { const b = e.getBoundingClientRect(); return b.width && b.right > r.right + 1; })
    .map(e => e.tagName + ' ' + e.textContent.slice(0, 40)); }"""
LABELS = """() => { const s = document.getElementById('stage-frame').getBoundingClientRect();
  return Array.from(document.querySelectorAll('#motion-overlay [data-work-label] rect')).map(e => { const b = e.getBoundingClientRect();
    return { name: e.parentNode.textContent, x0: b.left - s.left, x1: b.right - s.left, y0: b.top - s.top, y1: b.bottom - s.top, w: s.width, h: s.height }; }); }"""

COLOURS = """async (hex) => { const bytes = Uint8Array.from(hex.match(/../g), h => parseInt(h, 16));
  const image = await createImageBitmap(new Blob([bytes])); const c = new OffscreenCanvas(image.width, image.height).getContext('2d');
  c.drawImage(image, 0, 0); return new Set(new Uint32Array(c.getImageData(0, 0, image.width, image.height).data.buffer)).size; }"""
LOSE_CONTEXT = """() => { const canvas = document.querySelector('#stage-frame canvas');
  canvas.getContext('webgl2').getExtension('WEBGL_lose_context').loseContext(); }"""


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve(folder):
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=str(folder)))
    Thread(target=server.serve_forever, daemon=True).start()
    return server, f'http://127.0.0.1:{server.server_port}/'


def label_problems(labels):
    found = [f"{a['name']} leaves the view" for a in labels
             if a['x0'] < 0 or a['y0'] < 0 or a['x1'] > a['w'] or a['y1'] > a['h']]
    for i, a in enumerate(labels):
        found += [f"{a['name']} covers {b['name']}" for b in labels[i + 1:]
                  if min(a['x1'], b['x1']) - max(a['x0'], b['x0']) > 1 and min(a['y1'], b['y1']) - max(a['y0'], b['y0']) > 1]
    return found


def check_overview(page, base_url, shot_prefix):
    page.goto(base_url + '#overview')
    page.wait_for_function(READY, timeout=120000)

    def seek_and_wait(t_sec):
        page.evaluate('(t) => window.__motionControl.seek(t)', t_sec)
        page.evaluate(FRAMES)

    # 1. Initial paused state at 0.0s and live metrics parity
    init_state = page.evaluate('window.__motionControl.getState()')
    assert init_state['viewMode'] == 'overview', init_state
    assert init_state['playing'] is False, init_state
    assert abs(init_state['currentT'] - 0.0) < 0.01, init_state
    assert init_state['cameraMode'] == 'Timeline', init_state
    assert page.locator('#btn-play').get_attribute('aria-pressed') == 'false'
    page.screenshot(path=shot_prefix + 'fhd-00s.png')

    m = page.evaluate('window.__motionMetrics')
    assert m['switches'] == 46, m
    assert m['keycaps'] == 46, m
    assert m['diodes'] == 46, m
    assert m['pins'] == 92, m
    assert m['wires'] == 16, m
    assert m['pads'] == 16, m
    assert m['fasteners'] == 38, m
    assert m['scanPointsTotal'] == 146, m
    assert m['stepsCount'] == GROUPS, m
    assert abs(m['durationSec'] - 36.0) < 0.01, m
    assert len(m['layers']) == 9, m['layers']
    assert len(m['bom']) == 16, m['bom']
    assert m['totalParts'] == PIECES, m['totalParts']
    for key in ('groups', 'layers', 'bom'):
        assert sum(row['count'] for row in m[key]) == PIECES, m[key]
    assert sum(s['pieces'] for s in m['workSteps']) == PIECES, m['workSteps']
    assert m['keycapsByWidth'] == {'1': 43, '1.25': 1, '2': 1, '2.25': 1}, m['keycapsByWidth']
    assert m['printStats']['bodyCount'] == 13 and m['printStats']['uniqueStls'] == 11, m['printStats']
    assert m['cadVerification'] and m['cadVerification']['overlaps'] == 0, m['cadVerification']
    assert 280.0 < m['widthMm'] < 340.0 and 100.0 < m['depthMm'] < 140.0, m
    assert 1.5 < m['tiltDeg'] < 3.5, m['tiltDeg']

    # 2. Timeline phases
    seek_and_wait(1.8)
    w_text = page.locator('[data-dim="width"]').text_content() or ''
    tilt_text = page.locator('[data-dim="tilt"]').text_content() or ''
    assert f'{m["widthMm"]:.1f}' in w_text and '°' in tilt_text, (w_text, tilt_text, m['widthMm'])
    page.screenshot(path=shot_prefix + 't01-dims.png')

    seek_and_wait(3.4)
    page.screenshot(path=shot_prefix + 't03-explode.png')

    # the plate module: screwed into the case, taken out again without its screws, screwed in for good
    shown = lambda: set(page.evaluate('window.__motionControl.getState()')['shownParts'])
    seek_and_wait(6.5)
    assert {'m3-upper', 'switches', 'PLATE_L_SPLIT_V1'} <= shown() and not {'diodes', 'controller'} & shown(), shown()
    page.screenshot(path=shot_prefix + 't06-switches.png')
    seek_and_wait(7.9)
    assert 'm3-upper' not in shown() and {'diodes', 'controller', 'switches', 'housing'} <= shown(), shown()
    page.screenshot(path=shot_prefix + 't07-wiring.png')

    seek_and_wait(8.7)
    bolt_tag = page.locator('#hud-bolt-tag')
    assert bolt_tag.is_visible() and 'M3×10' in bolt_tag.inner_text(), bolt_tag.inner_text()
    st87 = page.evaluate('window.__motionControl.getState()')
    assert st87['activeBoltGuides'] >= 6, st87
    page.screenshot(path=shot_prefix + 't08-bolts.png')

    seek_and_wait(10.7)
    assert not page.locator('#hud-bolt-tag').is_visible()
    page.screenshot(path=shot_prefix + 't10-hold.png')

    seek_and_wait(14.0)
    tel = page.locator('#hud-telemetry')
    assert tel.is_visible() and '나사·자석' in tel.inner_text() and '스위치 핀' in tel.inner_text(), tel.inner_text()
    page.screenshot(path=shot_prefix + 't14-xray.png')

    seek_and_wait(18.0)
    svg_txt = page.locator('#motion-overlay').text_content() or ''
    assert 'Pro Micro' in svg_txt and 'M3×10' in svg_txt and f'×{m["diodes"]}' in svg_txt, svg_txt
    page.screenshot(path=shot_prefix + 't18-core.png')

    seek_and_wait(22.2)
    warn_badge = page.locator('[data-closeup-badge="warn"]')
    assert warn_badge.is_visible() and '틈 +' in (warn_badge.text_content() or ''), warn_badge.text_content()
    page.screenshot(path=shot_prefix + 't22-seat-warn.png')

    seek_and_wait(24.2)
    ok_badge = page.locator('[data-closeup-badge="ok"]')
    assert ok_badge.is_visible() and '안착 0.0 mm ✓' in (ok_badge.text_content() or ''), ok_badge.text_content()
    page.screenshot(path=shot_prefix + 't24-seat-ok.png')

    seek_and_wait(29.5)
    assert page.locator('#hud-bom').is_visible()
    assert page.locator('.bom-card').count() == 16
    assert page.evaluate(
        "Array.from(document.querySelectorAll('.bom-card img')).every(img => img.complete && img.naturalWidth > 0)"
    ), 'one or more BOM 3D thumbnails failed to load'
    dom_bom_sum = page.evaluate(
        "Array.from(document.querySelectorAll('.bom-card')).reduce((a, el) => a + Number(el.dataset.count), 0)"
    )
    assert dom_bom_sum == m['totalParts'], (dom_bom_sum, m['totalParts'])
    plate_card = page.locator('.bom-card[data-bom-id="bom-plate"]')
    plate_card.click()
    assert plate_card.get_attribute('aria-pressed') == 'true'
    plate_card.click()
    page.screenshot(path=shot_prefix + 't29-bom.png')

    seek_and_wait(35.5)
    assert page.locator('#hud-report').is_visible()
    assert 'mm' in page.locator('#rep-env').inner_text()
    assert 'cm³' in page.locator('#rep-print').inner_text()
    assert '38개' in page.locator('#rep-fast').inner_text()
    assert '46키' in page.locator('#rep-keys').inner_text()
    assert '4행 × 12열' in page.locator('#rep-matrix').inner_text()
    assert f'겹침 0 ✓ ({PIECES}개)' in page.locator('#rep-fit').inner_text(), page.locator('#rep-fit').inner_text()
    fit = json.loads(VERIFICATION.read_text(encoding='utf-8'))['mount_switch_pin_fit']
    pin = min(v['min_distance_mm'] for v in fit['mounts'].values() if v['min_distance_mm'] is not None)
    assert pin >= fit['target_mm'], fit
    assert f'핀 {pin:.2f}' in page.locator('#rep-fit-sub').inner_text(), (pin, page.locator('#rep-fit-sub').inner_text())
    page.screenshot(path=shot_prefix + 't35-report.png')

    # 3. 9-layer visibility toggles, SOLO & ALL reset
    seek_and_wait(0.0)
    page.locator('.layer-btn[data-layer="case"]').click()
    page.evaluate(FRAMES)
    assert 'case' in page.evaluate('window.__motionControl.getState().hiddenLayers')
    page.evaluate('window.__motionControl.soloLayer("plate")')
    page.evaluate(FRAMES)
    assert len(page.evaluate('window.__motionControl.getState().hiddenLayers')) == 8
    page.locator('#btn-layers-all').click()
    page.evaluate(FRAMES)
    assert len(page.evaluate('window.__motionControl.getState().hiddenLayers')) == 0

    # 2-mode camera: underside shutoff, UserOverride stability across scrub, Play blend
    page.evaluate('() => { window.__motionControl.setLayer("case", false); window.__motionControl.setPreset("bottom", 0); }')
    page.evaluate(FRAMES)
    st_btm = page.evaluate('window.__motionControl.getState()')
    assert st_btm['cameraMode'] == 'UserOverride', st_btm
    assert st_btm['groundVisible'] is False, st_btm
    pose_before = st_btm['cameraPose']
    seek_and_wait(5.0)
    pose_after = page.evaluate('window.__motionControl.getState().cameraPose')
    assert abs(pose_before['azimuthDeg'] - pose_after['azimuthDeg']) < 0.01, (pose_before, pose_after)
    assert abs(pose_before['elevationDeg'] - pose_after['elevationDeg']) < 0.01, (pose_before, pose_after)
    page.screenshot(path=shot_prefix + 'case-off-btm.png')
    page.evaluate('window.__motionControl.resetView()')
    page.evaluate(FRAMES)
    assert page.evaluate('window.__motionControl.getState().cameraMode') == 'Timeline'

    # Group buttons & scrubber return
    for group in range(1, GROUPS + 1):
        btn = page.locator(f'.step-btn[data-step="{group}"]')
        btn.click()
        page.evaluate(FRAMES)
        assert btn.get_attribute('aria-pressed') == 'true'
    page.screenshot(path=shot_prefix + 'group-last.png')
    page.locator('#timeline-scrubber').evaluate("el => { el.value = '5'; el.dispatchEvent(new Event('input', { bubbles: true })); }")
    assert page.evaluate('window.__motionControl.getState().manualStep') is None

    # The button to the drawings, and every drawing loads
    page.locator('#btn-spec').click()
    page.wait_for_function("Math.abs(document.getElementById('diagrams').getBoundingClientRect().top) < innerHeight", timeout=10000)
    loaded = page.evaluate(IMAGES_LOADED, '#diagrams')
    assert len(loaded) >= 10 and all(loaded), loaded
    page.evaluate('window.scrollTo(0, 0)')
    return m


def check_steps(page, base_url, shot_prefix, data):
    """Every work step at desktop width, then the ways to move between them."""
    page.goto(base_url + '#start')
    page.wait_for_function(READY, timeout=120000)
    cards = page.locator('.card')
    assert cards.count() == STEPS + 1, cards.count()
    expected = data['work_steps']
    assert len(expected) == STEPS and [s['n'] for s in expected] == list(range(1, STEPS + 1)), len(expected)
    procedural = set(data['procedural_parts'])
    problems = []
    for step in expected:
        page.evaluate('(id) => window.__guide.open(id)', step['id'])
        page.evaluate(FRAMES)
        state = page.evaluate('window.__motionControl.getState()')
        assert state['viewMode'] == 'steps' and state['workStep'] == step['n'], (step['id'], state['workStep'])
        shown, wanted = set(state['shownParts']), set(step['visible'])
        assert shown - procedural == wanted - procedural, (step['id'], sorted(shown ^ wanted))
        assert (shown ^ wanted) <= procedural, (step['id'], sorted(shown ^ wanted))
        card = page.locator(f"#card-{step['id']}")
        assert card.is_visible() and page.locator('.card:visible').count() == 1, step['id']
        for part in ('.todo li', '.good dd'):
            assert card.locator(part).count() >= 1, (step['id'], part)
        assert step['title'] in card.locator('h2').inner_text(), step['id']
        assert all(page.evaluate(IMAGES_LOADED, f"#card-{step['id']}")), f"step {step['id']}: an image did not load"
        labels = page.evaluate(LABELS)
        assert len(labels) == len(step['labels']), (step['id'], len(labels), len(step['labels']))
        problems += [f"step {step['n']}: {p}" for p in label_problems(labels)]
    assert not problems, problems

    # Buttons, keys, list, links and address
    now = lambda: page.evaluate('window.__guide.getState()')
    page.evaluate('window.__guide.open(0)')
    page.locator('#step-next').click()
    assert now()['current'] == 1 and now()['done'] == [] and page.url.endswith('#step-prep'), now()
    page.locator('#step-next').click()
    assert now()['current'] == 2 and now()['done'] == ['prep'], now()
    page.locator('#step-prev').click()
    assert now()['current'] == 1, now()
    page.keyboard.press('ArrowRight')
    page.keyboard.press('ArrowRight')
    assert now()['current'] == 3, now()
    page.keyboard.press('ArrowLeft')
    page.keyboard.press('d')
    assert now()['current'] == 2 and set(now()['done']) == {'prep', 'magnet'}, now()
    page.locator('#step-list-box > summary').click()
    page.locator('#step-list a[data-n="11"]').click()
    assert now()['id'] == 'wire' and not page.locator('#step-list-box').evaluate('(e) => e.open'), now()
    page.locator('#card-wire .tick input').check()
    assert f'3 / {STEPS}' in page.locator('#step-progress').inner_text(), page.locator('#step-progress').inner_text()

    # Progress stays over a reload, which goes to the linked step; without a link to the first open one
    page.reload()
    page.wait_for_function(READY, timeout=120000)
    assert now()['id'] == 'wire' and set(now()['done']) == {'prep', 'magnet', 'wire'}, now()
    page.goto('about:blank')
    page.goto(base_url)
    page.wait_for_function(READY, timeout=120000)
    assert now()['id'] == 'insert', now()
    page.evaluate("location.hash = '#step-9'")
    page.wait_for_function("window.__guide.getState().current === 9")

    # Large figure
    page.evaluate("window.__guide.open('wire')")
    page.locator('#card-wire .diagrams a').last.click()
    big = page.locator('#figure-box')
    assert big.is_visible() and page.locator('#figure-img').evaluate('(i) => i.decode().then(() => i.naturalWidth > 0)')
    page.keyboard.press('ArrowRight')
    assert now()['id'] == 'wire', 'a key moved the step behind the large figure'
    page.keyboard.press('Escape')
    assert not big.is_visible()

    # Clearing the marks takes two presses
    page.locator('#step-list-box > summary').click()
    page.locator('#step-reset').click()
    assert len(now()['done']) == 3, now()
    page.locator('#step-reset').click()
    assert now()['done'] == [], now()
    page.locator('#step-list-box > summary').click()

    # The two tabs
    page.locator('[data-open="overview"]').first.click()
    assert now()['mode'] == 'overview' and page.evaluate('window.__motionControl.getState().viewMode') == 'overview'
    page.locator('[data-open="steps"]').first.click()
    assert now()['mode'] == 'steps' and now()['id'] == 'wire', now()


def check_places(browser, base_url, errors):
    """A step opens at the same scroll position however it is opened, and the 3D view is on the screen."""
    places = {}
    for width, height in ((390, 844), (768, 1024), (1440, 900)):
        # animations and smooth scrolling stay on, as for most readers
        page = browser.new_page(viewport={'width': width, 'height': height})
        page.on('pageerror', lambda e: errors.append(str(e)))

        def load(address=None):
            page.goto('about:blank') if address else None
            page.goto(base_url + address) if address else page.reload()
            page.wait_for_function(READY, timeout=120000)

        def where(how, step):
            page.wait_for_function('(id) => window.__guide.getState().id === id', arg=step, timeout=10000)
            page.wait_for_timeout(700)   # a smooth scroll or a late scroll of the browser would show by now
            y, top, bottom, screen = page.evaluate("""() => { const b = document.getElementById('motion-canvas').getBoundingClientRect();
                return [window.scrollY, b.top, b.bottom, window.innerHeight]; }""")
            assert top >= -1 and bottom <= screen + 1, f'{width} px, {how}: the 3D view is off the screen (scrollY {y}, {top}..{bottom})'
            return how, round(y)

        load('#step-mcu')
        found = [where('address', 'mcu')]
        page.locator('#step-prev').click()
        found.append(where('button', 'wire'))
        page.evaluate('window.scrollTo({ top: document.body.scrollHeight, behavior: "instant" })')
        page.locator('#step-next').evaluate('(b) => b.click()')
        found.append(where('button from the end of the page', 'mcu'))
        page.go_back()
        found.append(where('back', 'wire'))
        page.evaluate('window.scrollTo({ top: 900, behavior: "instant" })')
        page.go_forward()
        found.append(where('forward', 'mcu'))
        page.evaluate('window.scrollTo({ top: 900, behavior: "instant" })')
        load()
        found.append(where('reload', 'mcu'))
        page.evaluate("location.hash = '#step-wire'")
        found.append(where('address changed by hand', 'wire'))
        page.locator('#step-list-box > summary').click()
        page.locator('#step-list a[data-n="6"]').click()
        found.append(where('step list', 'trial'))
        page.evaluate("window.__guide.open('start')")
        page.locator('#card-start a[href="#step-insert"]').first.click()
        found.append(where('link in the text', 'insert'))
        page.evaluate("document.getElementById('parts').scrollIntoView({ behavior: 'instant' })")
        page.evaluate("location.hash = '#parts'")
        page.go_back()
        found.append(where('back from the parts table', 'insert'))
        assert len({y for _, y in found}) == 1, f'{width} px: steps open at different places: {found}'
        page.go_forward()
        page.wait_for_function("Math.abs(document.getElementById('parts').getBoundingClientRect().top) < innerHeight / 2", timeout=10000)
        places[width] = found[0][1]
        page.close()
    return places


def check_viewports(page, shot_prefix, data):
    results = {}
    for label, vw, vh in VIEWPORTS:
        page.set_viewport_size({'width': vw, 'height': vh})
        page.evaluate('window.scrollTo(0, 0)')
        for t in (3.4, 18.0, 29.5, 35.5):
            page.evaluate("(t) => { window.__guide.open('overview'); window.__motionControl.seek(t); }", t)
            page.evaluate(FRAMES)
            assert not page.evaluate(OVERFLOW), f'Horizontal overflow at {label}, {t} s'
            if label in ('1280x800', '390x844') and t in (29.5, 35.5):
                page.screenshot(path=f'{shot_prefix}vp-{label}-{t:.0f}s.png')
        steps = data['work_steps'] if vw == 390 else [s for s in data['work_steps'] if s['id'] in ('case-loose', 'wire', 'module')]
        for step in steps:
            page.evaluate('(id) => window.__guide.open(id)', step['id'])
            page.evaluate(FRAMES)
            assert not page.evaluate(OVERFLOW), f"Horizontal overflow at {label}, step {step['id']}"
            assert not page.evaluate(CARD_OVERFLOW), (label, step['id'], page.evaluate(CARD_OVERFLOW))
            found = label_problems(page.evaluate(LABELS))
            assert not found, (label, step['id'], found)
            assert page.locator('#step-next').is_visible(), (label, step['id'])
            box = page.locator('#motion-canvas').bounding_box()
            assert box['x'] >= 0 and box['x'] + box['width'] <= vw + 1, (label, step['id'], box)
        page.screenshot(path=f'{shot_prefix}vp-{label}-step.png')
        if vw == 390:
            hidden = page.evaluate("Array.from(document.querySelectorAll('.docs .tbl')).filter(t => t.scrollWidth > t.clientWidth + 1).length")
            assert not hidden, f'{hidden} tables are cut off at {label}'
            assert page.locator('.docs td:not([data-label])').count() == 0
        results[label] = 'ok'
    return results


def check_movement(browser, base_url, data, errors):
    page = browser.new_page(viewport={'width': 1280, 'height': 800})
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(base_url + '#step-seam')
    page.wait_for_function(READY, timeout=120000)
    page.evaluate("window.__guide.open('trial')")
    page.wait_for_function("window.__motionControl.getState().stepProgress === 1", timeout=60000)
    state = page.evaluate('window.__motionControl.getState()')
    assert state['workStep'] == 6 and 'REAR_REST_1_V5' in state['shownParts'], state

    # Taking the module out: at first everything is seated, at the end only the module and its M3 screws are up
    page.evaluate("window.__guide.open('press')")
    heights = "() => { const s = window.__motionControl.getState(); return [s.stepProgress, s.offsets]; }"
    first = page.evaluate(heights)
    assert first[0] < .5 and not any(first[1].values()), first
    page.wait_for_function("window.__motionControl.getState().stepProgress === 1", timeout=60000)
    page.evaluate(FRAMES)
    up = page.evaluate(heights)[1]
    lifted = {pid for pid, z in up.items() if z > 20}
    assert lifted == set(next(s for s in data['work_steps'] if s['id'] == 'press')['lift_out']), up
    page.close()


def check_quality(browser, base_url, errors):
    """Software rendering gets the low level; each level draws a picture, then stops; a lost context shows the stills."""
    found = {}
    for query in ('', 'high', 'medium', 'low'):
        page = browser.new_page(viewport={'width': 390, 'height': 480}, reduced_motion='reduce')
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('console', lambda m: errors.append(m.text[:300]) if m.type == 'error' and 'THREE' in m.text else None)
        page.goto(base_url + (f'?quality={query}&debug=1' if query else '') + '#step-cover')
        page.wait_for_function(READY, timeout=120000)
        page.wait_for_function('window.__motionControl.getState().idle', timeout=60000)
        page.wait_for_timeout(300)
        before = page.evaluate('window.__motionControl.getState()')
        assert before['quality'] == (query or 'low') and before['qualityFixed'] == bool(query), (query, before)
        page.wait_for_timeout(500)
        assert page.evaluate('window.__motionControl.getState().frames') == before['frames'], f'{query}: drawing while still'
        colours = page.evaluate(COLOURS, page.locator('#stage-frame').screenshot(type='png').hex())
        assert colours > 200, f'{query or "auto"}: the picture is blank ({colours} colours)'
        found[query or 'auto'] = colours
        if not query:
            for level in ('medium', 'low'):
                page.evaluate('(level) => window.__motionControl.setQuality(level)', level)
                assert page.evaluate('document.documentElement.dataset.quality') == level
            page.evaluate(LOSE_CONTEXT)
            page.wait_for_function("document.documentElement.dataset.motionFallback === '1'", timeout=30000)
            assert page.locator('#card-cover .todo li').first.is_visible()
        page.close()
    return found


def check_missing_scripts(browser, base_url, data, errors):
    """A script of the page or of the 3D library that does not arrive: asked for once more, then the stills and a button."""
    gave_up = "document.documentElement.dataset.motionFallback === '1'"
    tries = {}
    for name in ('motion/surface.js', 'vendor/GLTFLoader.js', 'motion/steps.js'):
        page = browser.new_page(viewport={'width': 390, 'height': 844}, reduced_motion='reduce')
        page.on('pageerror', lambda e: errors.append(str(e)))
        asked = []

        def refuse(route):
            asked.append(route.request.url)
            route.abort('connectionrefused')

        page.route(f'**/{name}*', refuse)
        page.goto(base_url + '#step-seam')
        page.wait_for_function(gave_up, timeout=12000)
        assert len(asked) == 2, f'{name}: asked for {len(asked)} times'
        assert page.locator('#motion-loading').is_hidden() and page.locator('#motion-fallback').is_visible(), name
        assert page.locator('#btn-reload').is_visible() and not page.evaluate(OVERFLOW), name
        if name == 'motion/steps.js':
            assert page.locator('.card .todo:visible').count() == STEPS, 'without steps.js every step must be open'
        else:
            page.click('#step-next')
            step = page.evaluate('window.__guide.getState()')
            following = [s['id'] for s in data['work_steps']].index('seam') + 1
            assert step['id'] == data['work_steps'][following]['id'] and step['done'] == ['seam'], (name, step)
            assert page.locator(f"#card-{step['id']} .todo li").first.is_visible(), name
            if page.locator('.card img.still').count():
                assert page.locator(f"#card-{step['id']} img.still").is_visible(), name
        page.unroute(f'**/{name}*')
        page.click('#btn-reload')
        page.wait_for_function(READY, timeout=120000)
        assert page.locator('#motion-fallback').is_hidden() and page.locator('#motion-canvas canvas').is_visible(), name
        page.close()

        # one lost request: the second one brings the 3D view without the reader doing anything
        page = browser.new_page(viewport={'width': 390, 'height': 844}, reduced_motion='reduce')
        page.on('pageerror', lambda e: errors.append(str(e)))
        asked = []
        page.route(f'**/{name}*', lambda route: (asked.append(1), route.abort('connectionrefused') if len(asked) == 1 else route.continue_()))
        page.goto(base_url)
        page.wait_for_function(READY, timeout=120000)
        assert page.locator('#motion-fallback').is_hidden(), name
        tries[name] = len(asked)
        page.close()
    return tries


def check_reading(browser, base_url, data):
    """No WebGL, no JavaScript, print: every step with its instructions, its still and its figures."""
    page = browser.new_page(viewport={'width': 1280, 'height': 800})
    page.add_init_script("""
        const orig = HTMLCanvasElement.prototype.getContext;
        HTMLCanvasElement.prototype.getContext = function(type, ...args) {
            if (type && type.includes('webgl')) return null;
            return orig.call(this, type, ...args);
        };
    """)
    page.goto(base_url)
    page.wait_for_function("document.documentElement.dataset.motionFallback === '1'", timeout=30000)
    assert page.locator('#motion-fallback').is_visible() and page.locator('#btn-reload').is_hidden()
    page.evaluate("window.__guide.open('trial')")
    assert page.locator('#card-trial .todo li').first.is_visible()
    has_stills = page.locator('.card img.still').count()
    if has_stills:
        assert has_stills >= STEPS and page.locator('#card-trial img.still').is_visible()
        assert all(page.evaluate(IMAGES_LOADED, '.card')), 'a still or a figure did not load'
    page.emulate_media(media='print')
    assert page.locator('.card .todo:visible').count() == STEPS, page.locator('.card .todo:visible').count()
    if has_stills:
        assert page.locator('.card img.still:visible').count() >= STEPS
    page.close()

    context = browser.new_context(viewport={'width': 1280, 'height': 800}, java_script_enabled=False)
    page = context.new_page()
    page.goto(base_url)
    assert page.locator('.card .todo:visible').count() == STEPS, page.locator('.card .todo:visible').count()
    context.close()
    return has_stills


def overview_result(m):
    return {
        'groups': m['stepsCount'],
        'layers': len(m['layers']),
        'total_parts': m['totalParts'],
        'switches': m['switches'],
        'pins': m['pins'],
        'diodes': m['diodes'],
        'fasteners': m['fasteners'],
        'bom_cards': len(m['bom']),
        'dims_mm': [m['widthMm'], m['depthMm'], m['heightMm']],
        'tilt_deg': m['tiltDeg'],
        'cad_overlaps': m['cadVerification']['overlaps'],
    }


PARTS = ('overview', 'steps', 'places', 'quality', 'failures')


def run(base_url, shot_prefix, executable=None, parts=PARTS):
    """Every check, or some of PARTS. The parts open their own pages and do not depend on each other."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=executable or os.environ.get('BROWSER_EXECUTABLE', CHROME),
            headless=True,
            args=['--enable-webgl', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
        )
        errors = []
        page = browser.new_page(viewport={'width': 1920, 'height': 1080}, device_scale_factor=1, reduced_motion='reduce')
        page.on('pageerror', lambda e: errors.append(str(e)))
        data = page.request.get(base_url + 'assembly.json').json()
        result = {}
        if 'overview' in parts:
            result.update(overview_result(check_overview(page, base_url, shot_prefix)))
            page.goto('about:blank')
        if 'steps' in parts:
            check_steps(page, base_url, shot_prefix, data)
            result.update(work_steps=len(data['work_steps']), viewports=check_viewports(page, shot_prefix, data))
        if 'places' in parts:
            result['step_scroll_y'] = check_places(browser, base_url, errors)
            check_movement(browser, base_url, data, errors)
        if 'quality' in parts:
            result['quality_colours'] = check_quality(browser, base_url, errors)
            result.update(stills=check_reading(browser, base_url, data), fallback='passed')
        if 'failures' in parts:
            result['missing_scripts'] = check_missing_scripts(browser, base_url, data, errors)
        browser.close()

    assert not errors, errors
    return {'parts': list(parts), **result, 'page_errors': errors}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--site', help='build folder to serve (default: use GUIDE_URL)')
    ap.add_argument('--part', nargs='+', choices=PARTS, default=list(PARTS),
                    help='check only these parts (default: all); they can run side by side to save time')
    a = ap.parse_args()
    shots = os.environ.get('GUIDE_SHOT_PREFIX', str(Path(__file__).resolve().parent / '.cache' / 'motion-'))
    Path(shots).parent.mkdir(parents=True, exist_ok=True)
    if a.site:
        server, url = serve(Path(a.site).resolve())
        try:
            result = run(url, shots, parts=a.part)
        finally:
            server.shutdown()
    else:
        result = run(os.environ.get('GUIDE_URL', 'http://127.0.0.1:8766/'), shots, parts=a.part)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
