#!/usr/bin/env python3
"""Look at the current page code (motion/*.js, motion.css, guide.css, start.js) on an already published build, without SolidCraft.

The text, the figures and the meshes are those of the published build; only the code and the styles are the local ones.
It stops when the published build is for another CAD model or another data format. The result is a UI preview, not a
build of the guide: full builds come from build_guide.py.
Input: the folder of the published guide (index.html, assembly.json, models/, img/).
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import assembly

HERE = Path(__file__).resolve().parent


def build(source, out):
    spec = json.loads((HERE / 'guide_v5.json').read_text(encoding='utf-8'))
    config = json.loads((HERE / spec['interactive']).read_text(encoding='utf-8'))
    data = json.loads((source / 'assembly.json').read_text(encoding='utf-8'))
    expected = hashlib.sha256((HERE / spec['model']).read_bytes()).hexdigest()
    if data['model_sha'] != expected:
        raise SystemExit('Published meshes are for a different CAD model; do not reuse.')
    if data['schema_version'] != config['schema_version']:
        raise SystemExit(f"Published data has schema {data['schema_version']}, the page code needs {config['schema_version']}.")
    if out == source or source in out.parents:
        raise SystemExit('The preview must not be written into the published folder.')
    out.mkdir(parents=True, exist_ok=True)
    for name in ('models', 'img'):
        shutil.copytree(source / name, out / name, dirs_exist_ok=True)
    shutil.copyfile(source / 'assembly.json', out / 'assembly.json')
    assembly.copy_assets(out)
    css = (HERE / 'assets/guide.css').read_text(encoding='utf-8')
    page = (source / 'index.html').read_text(encoding='utf-8')
    page, styles = re.subn(r'(<style>\n).*?(</style>\n<link rel="stylesheet" href="motion/motion.css">)',
                           lambda m: m[1] + css + m[2], page, count=1, flags=re.S)
    # a build from before start.js loads controller.js by its own tag and is left as it is
    start = (HERE / 'assets/start.js').read_text(encoding='utf-8')
    page = re.sub(r'(<script type="module">\n).*?(</script>\n</body>)', lambda m: m[1] + start + m[2], page, count=1, flags=re.S)
    page, titles = re.subn(r'<title>(.*?)</title>', r'<title>UI 미리보기 · \1</title>', page, count=1)
    if (styles, titles) != (1, 1):
        raise SystemExit('The published index.html does not have the expected head.')
    (out / 'index.html').write_text(page, encoding='utf-8', newline='\n')
    print(f"UI preview: {out} · {len(data['work_steps'])} steps · matching model {expected[:12]}")


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--published', type=Path, required=True)
    ap.add_argument('--out', type=Path, default=HERE / 'out_preview')
    a = ap.parse_args()
    build(a.published.resolve(), a.out.resolve())
