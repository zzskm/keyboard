"""Build the current guide and capture every work step (desktop and phone) and the key frames of the 36 s overview.

The captures and review.json go to guide/.cache/visual-review/<run>/. The site is built in a temporary folder that is
removed at the end, also after an error; a run that fails leaves no folder behind.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp

import work_steps
from build_guide import DEFAULT_CLI, file_sha256
from check_browser import CHROME, FRAMES, IMAGES_LOADED, serve

HERE = Path(__file__).resolve().parent
MOTION_KEYFRAMES = (
    ('t00-0s-idle', 0.0),
    ('t01-8s-dims', 1.8),
    ('t03-4s-explode', 3.4),
    ('t06-5s-switches', 6.5),
    ('t07-4s-lift-out', 7.4),
    ('t08-7s-hero-bolts', 8.7),
    ('t10-7s-hold', 10.7),
    ('t14-0s-xray', 14.0),
    ('t18-0s-core', 18.0),
    ('t22-2s-seat-warn', 22.2),
    ('t24-2s-seat-ok', 24.2),
    ('t29-5s-bom', 29.5),
    ('t35-5s-report', 35.5),
)


def capture(site, evidence, steps, views):
    from playwright.sync_api import sync_playwright

    server, url = serve(site)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=os.environ.get('BROWSER_EXECUTABLE', CHROME),
                args=['--enable-webgl', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
            )
            errors, captures = [], []

            def open_page(width, height):
                page = browser.new_page(viewport={'width': width, 'height': height}, reduced_motion='reduce')
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(url)
                page.wait_for_function("document.documentElement.dataset.motionReady === '1'", timeout=120000)
                return page

            desktop = open_page(1440, 900)
            if 'motion' in views:
                frame_images = []
                desktop.evaluate("window.__guide.open('overview')")
                for label, t_sec in MOTION_KEYFRAMES:
                    desktop.evaluate('(t) => window.__motionControl.seek(t)', t_sec)
                    desktop.evaluate(FRAMES)
                    name = f'motion-{label}.png'
                    desktop.locator('#motion-stage').screenshot(path=evidence / name)
                    frame_images.append(name)

                # Underside without the case
                desktop.evaluate('() => { window.__motionControl.seek(0); window.__motionControl.setLayer("case", false); window.__motionControl.setPreset("bottom", 0); }')
                desktop.evaluate(FRAMES)
                name = 'motion-case-off-btm.png'
                desktop.locator('#motion-stage').screenshot(path=evidence / name)
                frame_images.append(name)
                desktop.evaluate('() => window.__motionControl.resetView()')
                captures.append({'id': 'timeline', 'title': '36.0s overview + underside', 'images': frame_images})

            phone = open_page(390, 844)
            for n, step in steps:
                images = []
                for kind, page in (('desktop', desktop), ('phone', phone)):
                    page.evaluate('(id) => window.__guide.open(id)', step['id'])
                    page.evaluate(IMAGES_LOADED, f"#card-{step['id']}")
                    page.evaluate(FRAMES)
                    name = f"step{n:02}-{step['id']}-{kind}.png"
                    if kind == 'phone':
                        page.locator('#work').screenshot(path=evidence / name)
                    else:
                        page.screenshot(path=evidence / name)
                    images.append(name)
                captures.append({'id': step['id'], 'title': step['title'], 'images': images})
            browser.close()
            if errors:
                raise RuntimeError('browser errors: ' + '; '.join(errors))
            return captures
    finally:
        server.shutdown()


def main():
    spec = json.loads((HERE / 'guide_v5.json').read_text(encoding='utf-8'))
    every = work_steps.flatten(spec)
    ids = [s['id'] for s in every]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--steps', nargs='+', default=ids, help='work step ids (default: all): ' + ' '.join(ids))
    parser.add_argument('--views', nargs='+', choices=('motion', 'steps-only'), default=['motion'],
                        help='motion = 36s keyframes + underside + requested steps; steps-only = steps only')
    parser.add_argument('--cli', default=str(DEFAULT_CLI))
    args = parser.parse_args()
    unknown = sorted(set(args.steps) - set(ids))
    if unknown:
        parser.error('unknown step(s): ' + ', '.join(unknown) + '. Available: ' + ', '.join(ids))
    steps = [(s['n'], s) for s in every if s['id'] in args.steps]

    manifest_path = (HERE / spec['reference_manifest']).resolve()
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    source = manifest_path.parent / manifest['source']
    model = HERE / spec['model']
    source_sha, model_sha = file_sha256(source), file_sha256(model)
    runs = HERE / '.cache' / 'visual-review'
    runs.mkdir(parents=True, exist_ok=True)
    evidence = Path(mkdtemp(dir=runs))
    try:
        with TemporaryDirectory(prefix='46es-review-') as folder:
            site = Path(folder) / 'site'
            subprocess.run([sys.executable, '-B', str(HERE / 'build_guide.py'),
                            '--assembly-only', '--out', str(site), '--cli', args.cli], check=True)
            built = json.loads((site / 'assembly.json').read_text(encoding='utf-8'))
            if built['model_sha'] != model_sha or file_sha256(model) != model_sha or file_sha256(source) != source_sha:
                raise RuntimeError('CAD changed during guide build; rerun visual review')
            if [s['id'] for s in built['work_steps']] != ids:
                raise RuntimeError('built guide steps differ from guide_v5.json')
            captures = capture(site, evidence, steps, args.views)
        report = {
            'status': 'pending_manual_review',
            'source_sha256': source_sha,
            'review_model_sha256': model_sha,
            'spec_sha256': {name: file_sha256(HERE / name) for name in ('guide_v5.json', spec['interactive'])},
            'steps': captures,
        }
        (evidence / 'review.json').write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    except BaseException:
        shutil.rmtree(evidence, ignore_errors=True)   # this run made it, and it holds no finished review
        raise
    print(f'Visual review files: {evidence}')
    print('Inspect the captures and record the visual verdict in the change report.')


if __name__ == '__main__':
    main()
