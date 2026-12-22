#!/usr/bin/env python3
"""Build the 46es design-review and assembly-guide page from a JSON spec.

The page follows the CAD model without hand work:
  solidcraft-cli eval      -> bodies (volume, bbox), parameters, timeline errors
  solidcraft-cli snapshot  -> one PNG per render in the spec (visible bodies, camera, section)
  model/measurements.csv   -> measurement status grid and header chip
  diagrams.py              -> mount, insert, seam, rest, switch, wiring, pin, snap, magnet, test and keycap figures (SVG)
                              from the generator sources
  trial_figs.py            -> the order 1 test pieces and how they go together (SVG)
  work_steps.py            -> stops on a step order nobody can build or on parts left over
The text (assembly steps, review notes) lives in the spec. Numbers in the text can be
tokens that are filled from the model: {{p:PARAM}} parameter value, {{v:BODY}} volume in cm3,
{{d:BODY}} bbox size, {{l:BODY}} longest plan (X/Y) size, {{n:PATTERN}} number of bodies matching a pattern
or @group, {{s:STEP}} number of a work step.

Usage (paths may be relative to this folder):
  python build_guide.py                                  # guide_v5.json -> out/
  python build_guide.py --out D:/work/zzskm.github.io/keyboard-46es --clean-img
  python build_guide.py --only hero,sec-so1              # re-render just these
Options: --spec FILE  --cli PATH  --jobs N  --skip-renders  --only IDS  --clean-img
Renders are cached in .cache/renders by the shape digest, appearance and list position of each body they
show + render settings (plan 3-4), so a text-only change or a rebuild that reproduces the bodies takes
seconds, and a model change re-renders only the views showing a changed body. The eval result is shared
by model hash (tools/cad_eval_cache.py).
"""
import argparse
import concurrent.futures as cf
import csv
import datetime
import fnmatch
import hashlib
import html
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

import assembly
import diagrams
import work_steps

HERE = Path(__file__).resolve().parent
CACHE = HERE / ".cache"
sys.path.insert(0, str(HERE.parent / "tools"))
sys.path.insert(0, str(HERE.parent / "inspection/scripts"))
from common import CLI as DEFAULT_CLI  # noqa: E402  (SOLIDCRAFT_CLI or the default install path)
FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600'
         '&family=IBM+Plex+Sans+KR:wght@400;500;600;700&display=swap">')


def die(msg):
    raise SystemExit(f"build_guide: {msg}")


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd, timeout=900):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout)
    if r.returncode:
        die(f"command failed ({r.returncode}): {' '.join(map(str, cmd))}\n{r.stderr[-2000:]}")
    return r


# ---------------------------------------------------------------- model data
def model_eval(cli, model, model_sha):
    """The shared evaluation cache (tools/cad_eval_cache.py, 46es/.cache/eval), keyed by the model bytes."""
    from cad_eval_cache import evaluation
    data, path = evaluation(model, cli)
    if not path.name.startswith(model_sha[:16]):
        die(f"{model} changed while the guide was built")
    return data


def expand(items, names, groups, where):
    out = []
    for it in items:
        if it.startswith("@"):
            if it[1:] not in groups:
                die(f"{where}: unknown group {it}")
            out += expand(groups[it[1:]], names, groups, where)
            continue
        hits = [n for n in names if fnmatch.fnmatchcase(n, it)]
        if not hits:
            die(f"{where}: pattern {it!r} matches no body in the model")
        out += hits
    seen, res = set(), []
    for n in out:
        if n not in seen:
            seen.add(n)
            res.append(n)
    return res


# ---------------------------------------------------------------- renders
def body_looks(model):
    """Per live body: its shape digest, its appearance entry and its position in the body list."""
    from cad_model import document, shape_digests
    appearances = document(model).get("appearances", {}).get("bodies", {})
    return {name: [digest, appearances.get(name), index]
            for index, (name, digest) in enumerate(shape_digests(model).items())}


def render_job(cli, model, looks, r, names, groups, cameras, defaults, cached_only=False):
    rid = r["id"]
    show = expand(r["show"], names, groups, rid)
    if r.get("hide"):
        hide = set(expand(r["hide"], names, groups, rid))
        show = [n for n in show if n not in hide]
    cam = r.get("camera", defaults["camera"])
    if isinstance(cam, str):
        if cam not in cameras:
            die(f"{rid}: unknown camera {cam}")
        cam = cameras[cam]
    w, h = r.get("size", defaults["size"])
    styles = []
    for s in r.get("style", []):
        opts = [f"{k}={s[k]}" for k in ("opacity", "color") if k in s]
        styles += [f"{n}:{','.join(opts)}" for n in expand([s["body"]], names, groups, rid)]
    script = [{"command": "browser.visibility", "params": {"visible": False, "folder": "all"}},
              {"command": "browser.visibility", "params": {"visible": True, "items": show}}]
    # Keyed by what the render shows (plan 3-4), not by the model file: a rebuild or a change to hidden bodies
    # keeps it. looks[n] = shape digest, appearance and list position (default colours follow the position).
    drawn = list(dict.fromkeys(show + [n for s in r.get("style", []) for n in expand([s["body"]], names, groups, rid)]))
    key_src = json.dumps({"bodies": {n: looks[n] for n in drawn}, "script": script, "camera": cam, "size": [w, h],
                          "section": r.get("section"), "styles": styles, "v": 2}, sort_keys=True)
    key = hashlib.sha256(key_src.encode()).hexdigest()[:20]
    rdir = CACHE / "renders"
    png = rdir / f"{rid}-{key}.png"
    if png.exists():
        return rid, png, False
    if cached_only:
        die(f"render {rid} is not cached for the current model/settings; run without --skip-renders/--only")
    rdir.mkdir(parents=True, exist_ok=True)
    sp = rdir / f"{rid}-{key}.script.json"
    tmp = rdir / f"{rid}-{key}.tmp.png"
    sp.write_text(json.dumps(script), encoding="utf-8")
    cmd = [cli, "snapshot", sp, "--in", model, "--out", tmp, "--width", w, "--height", h,
           "--camera", json.dumps(cam), "--no-grid", "--no-axes"]
    if r.get("section"):
        cmd += ["--section", r["section"]]
    for s in styles:
        cmd += ["--body", s]
    run(cmd)
    tmp.replace(png)
    sp.unlink(missing_ok=True)
    return rid, png, True


def step_bodies(spec, ctx):
    """CAD bodies of every part ID of the guide."""
    config = ctx.interactive
    printed = next(s for s in spec["sections"] if s["type"] == "parts")["printed"]
    patterns = {p["bodies"][0]: p["bodies"] for p in printed if p["bodies"][0] not in config["exclude_from_scene"]}
    patterns.update(config["hardware_bodies"])
    patterns.update({r["id"]: r["bodies"] for r in config["references"]})
    return {pid: expand(p, ctx.names, ctx.groups, pid) for pid, p in patterns.items()}


def step_renders(spec, config, ctx, bodies_of):
    """One still per work step for printing and for browsers without WebGL: the parts of that step, new ones in colour."""
    look = spec["step_render"]
    printed = [p for p in bodies_of if p in ctx.bodies]
    out = []
    for i, step in enumerate(ctx.steps):
        shown = work_steps.visible(ctx.steps, i, printed)
        hot = set(step.get("highlight", step.get("adds") or step.get("moves", [])))
        bodies = {p: bodies_of.get(p, []) for p in shown}          # the wires and diodes are not in the CAD
        boxes = [ctx.bodies[b]["bbox"] for p in (step["view"].get("focus") or shown) for b in bodies.get(p, [])]
        lo = [min(b["min"][k] for b in boxes) for k in range(3)]
        hi = [max(b["max"][k] for b in boxes) for k in range(3)]
        wide = max(b["max"][0] for p in shown for b in [ctx.bodies[n]["bbox"] for n in bodies[p]]) \
            - min(b["min"][0] for p in shown for b in [ctx.bodies[n]["bbox"] for n in bodies[p]])
        style = []
        for pid, names in bodies.items():
            if pid in hot and len(names) <= 60:
                style += [dict(body=n, color=look["highlight"]) for n in names]
            elif pid not in hot and pid.startswith("COVER_"):
                style += [dict(body=n, opacity=0.35) for n in names]
            elif pid not in hot and pid.startswith("PLATE_"):       # the CAD tells the halves apart by colour, the 3D view does not
                style += [dict(body=n, color=look["plate"]) for n in names]
        out.append(dict(id=f"st-{step['id']}", show=[n for names in bodies.values() for n in names], style=style, size=look["size"],
                        camera=dict(target=[round((a + b) / 2, 2) for a, b in zip(lo, hi)],
                                    yaw=round(math.radians(-step["view"]["az"]), 4), pitch=round(math.radians(step["view"]["el"]), 4),
                                    distance=round(look["distance_per_width"] * wide / step["view"].get("zoom", 1), 1), fov=look["fov"])))
    return out


# ---------------------------------------------------------------- text
TOKEN = re.compile(r"\{\{([pvdlns]):([^}]+)\}\}")


def fmt_num(v):
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return f"{v:.3f}".rstrip("0").rstrip(".")


class Ctx:
    def __init__(self, spec, ev, names, groups):
        self.spec, self.ev, self.names, self.groups = spec, ev, names, groups
        self.bodies = {b["name"]: b for b in ev["bodies"]}
        self.params = {p["name"]: p["value"] for p in ev["params"] if p.get("value") is not None}
        self.sizes = {}
        self.steps = work_steps.flatten(spec)
        self.step_no = {s['id']: s['n'] for s in self.steps}

    def dims(self, name):
        bb = self.bodies[name]["bbox"]
        return [bb["max"][i] - bb["min"][i] for i in range(3)]

    def text(self, s):
        if s is None:
            return ""
        if isinstance(s, list):
            return "".join(f"<p>{self.text(x)}</p>" for x in s)

        def rep(m):
            kind, arg = m.group(1), m.group(2).strip()
            if kind == "p":
                if arg not in self.params:
                    die(f"text token: unknown parameter {arg}")
                return fmt_num(self.params[arg])
            if kind == "s":
                if arg not in self.step_no:
                    die(f"text token: unknown step {arg}")
                return str(self.step_no[arg])
            if kind in "vdl" and arg not in self.bodies:
                die(f"text token: unknown body {arg}")
            if kind == "v":
                return f"{self.bodies[arg]['volume_mm3'] / 1000:.1f}"
            if kind == "d":
                return " × ".join(f"{x:.1f}" for x in self.dims(arg))
            if kind == "l":
                return f"{max(self.dims(arg)[:2]):.1f}"
            return str(len(expand([arg], self.names, self.groups, "text")))
        return TOKEN.sub(rep, s)


def tag_strip(s):
    return re.sub(r"<[^>]+>", "", s)


def pill(tone, text):
    return f'<span class="pill {html.escape(tone)}">{text}</span>'


def figure(ctx, rid, caption=None, alt=None, eager=False):
    w, h = ctx.sizes[rid]
    cap = ctx.text(caption) if caption else ""
    alt = alt or tag_strip(cap) or rid
    lazy = "" if eager else ' loading="lazy"'
    out = (f'<figure><a href="img/{rid}.png"><img src="img/{rid}.png" width="{w}" height="{h}"{lazy} '
           f'alt="{html.escape(alt)}"></a>')
    if cap:
        out += f"<figcaption>{cap}</figcaption>"
    return out + "</figure>"


def figs(ctx, items, cols=2):
    if not items:
        return ""
    cls = {1: "figs one", 3: "figs three"}.get(cols, "figs")
    return f'<div class="{cls}">' + "".join(figure(ctx, f["render"], f.get("caption"), f.get("alt")) for f in items) + "</div>"


# ---------------------------------------------------------------- measurements
def measurements(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    head = rows[0]
    col = {k: head.index(k) for k in ("id", "항목", "상태", "실측값")}
    return [{k: r[i] for k, i in col.items()} for r in rows[1:] if r and r[0].startswith("M")]


def measurement_chip(rows):
    done = sum(1 for r in rows if r["상태"].startswith("확정") or r["상태"].startswith("실측 확정"))
    first = sum(1 for r in rows if r["실측값"].strip())
    text = f"PSD60 실측 확정 {done} / {len(rows)}"
    if first:
        text += f" · 1차 기록 {first}항목"
    return pill("ok" if done == len(rows) else "wait", text)


# ---------------------------------------------------------------- sections
def sec_open(s, ctx):
    src = f'<p class="src">{ctx.text(s["src"])}</p>' if s.get("src") else ""
    return f'<section id="{s["id"]}">{src}<h2>{ctx.text(s["title"])}</h2>'


def lines_block(ctx, check=None, fix=None):
    out = ""
    for lab, cls, val in (("확인", "lb", check), ("안 맞으면", "lb fx", fix)):
        for v in ([val] if isinstance(val, str) else (val or [])):
            out += f'<div><span class="{cls}">{lab}</span><span>{ctx.text(v)}</span></div>'
    return f'<div class="lines">{out}</div>' if out else ""


def body_block(ctx, item):
    out = ""
    if item.get("text"):
        out += ctx.text(item["text"]) if isinstance(item["text"], list) else f"<p>{ctx.text(item['text'])}</p>"
    if item.get("list"):
        out += "<ul>" + "".join(f"<li>{ctx.text(x)}</li>" for x in item["list"]) + "</ul>"
    return out


def s_summary(s, ctx):
    cards = ""
    for c in s["cards"]:
        inner = f'<span class="k">{ctx.text(c["k"])}</span>'
        if c.get("big"):
            inner += f'<span class="big">{ctx.text(c["big"])}</span>'
        if c.get("text"):
            inner += f"<p>{ctx.text(c['text'])}</p>"
        if c.get("ol"):
            inner += "<ol>" + "".join(f"<li>{ctx.text(x)}</li>" for x in c["ol"]) + "</ol>"
        cards += f"<div>{inner}</div>"
    return sec_open(s, ctx) + f'<div class="sum">{cards}</div></section>'


def s_structure(s, ctx):
    lis = "".join(f'<li style="--sw:{l["color"]}"><span class="z">{ctx.text(l["z"])}</span>'
                  f'<span><b>{ctx.text(l["title"])}</b> {ctx.text(l["text"])}</span></li>' for l in s["layers"])
    body = f'<ol class="layers">{lis}</ol>'
    if s.get("note"):
        body += f'<p class="note">{ctx.text(s["note"])}</p>'
    body += figs(ctx, s.get("figs"), s.get("cols", 2))
    return sec_open(s, ctx) + f'<div class="stack">{body}</div></section>'


def s_fit(s, ctx):
    intro = "".join(f"<p>{ctx.text(p)}</p>" for p in s.get("intro", []))
    if s.get("note"):
        intro += f'<p class="note">{ctx.text(s["note"])}</p>'
    rows = ""
    for r in s["rows"]:
        def cell(main, sub):
            out = f'<span class="num">{ctx.text(main)}</span>' if r.get("numeric", True) else ctx.text(main)
            return out + (f"<small>{ctx.text(sub)}</small>" if sub else "")
        rows += (f"<tr><td>{ctx.text(r['where'])}</td><td>{cell(r['worst'], r.get('worst_sub'))}</td>"
                 f"<td>{cell(r['absorb'], r.get('absorb_sub'))}</td><td>{pill(r['tone'], ctx.text(r['verdict']))}</td>"
                 f"<td>{ctx.text(r['fix'])}</td></tr>")
    table = ('<div class="tbl wide"><table><thead><tr><th style="width:16%">맞닿는 곳</th><th style="width:19%">최악 어긋남</th>'
             '<th style="width:22%">설계가 흡수하는 양</th><th style="width:12%">판정</th><th>안 맞으면</th></tr></thead>'
             f"<tbody>{rows}</tbody></table></div>")
    return (sec_open(s, ctx) + f'<div class="stack"><div class="prose">{intro}</div>{table}'
            + figs(ctx, s.get("figs"), s.get("cols", 2)) + "</div></section>")


def progress(group, label, reset=False):
    btn = '<button type="button" class="reset" id="reset">체크 초기화</button>' if reset else ""
    return (f'<div class="progress"><span id="p-{group}" data-label="{label}">{label} 0 / 0</span>'
            f'<span class="meter"><i id="m-{group}"></i></span>{btn}</div>')


def s_issues(s, ctx):
    items = ""
    for it in s["items"]:
        items += (f'<li class="issue"><div class="head">{pill(it["tone"], ctx.text(it["tag"]))}<h3>{ctx.text(it["title"])}</h3></div>'
                  f'<label class="tick"><input type="checkbox" id="rv-{it["id"]}"> 검토함</label>'
                  f'<p>{ctx.text(it["text"])}</p></li>')
    return (sec_open(s, ctx) + progress("review", "검토")
            + f'<ul class="issues" data-group="review">{items}</ul></section>')


def s_parts(s, ctx):
    rows, small = "", []
    for p in s["printed"]:
        for b in p["bodies"]:
            if b not in ctx.bodies:
                die(f"parts: unknown body {b}")
        vol = sum(ctx.bodies[b]["volume_mm3"] for b in p["bodies"]) / 1000
        dims = ctx.dims(p["bodies"][0])
        size = " × ".join(f"{x:.0f}" for x in dims)
        d = sorted(dims, reverse=True)
        if not (d[2] >= 5 or (d[0] >= 10 and d[2] >= 2)):   # JLC3DP, MJF and SLA (model/print_v5/README.md)
            small.append(tag_strip(ctx.text(p["label"])))
        rows += (f"<tr><td>{ctx.text(p['label'])}<small><code>{html.escape(', '.join(p['bodies']))}</code></small></td>"
                 f'<td class="num">{p.get("qty", 1)}</td><td class="num">{vol:.1f} cm³</td><td class="num">{size}</td>'
                 f"<td>{ctx.text(p.get('orient', ''))}</td><td>{ctx.text(p.get('note', ''))}</td></tr>")
    total = sum(ctx.bodies[b]["volume_mm3"] for p in s["printed"] for b in p["bodies"]) / 1000
    printed = ('<div class="tbl wide"><table><thead><tr><th>출력 부품</th><th>수량</th><th>부피</th><th>X × Y × Z mm</th>'
               f'<th>출력 방향</th><th>내용</th></tr></thead><tbody>{rows}</tbody></table></div>')
    auto_note = f"부피와 크기는 모델에서 읽은 값이다(합계 {total:.1f} cm³)."
    auto_note += (f" JLC3DP의 최소 부품 크기(5 × 5 × 5 또는 10 × 2 × 2)보다 작은 부품: {', '.join(small)}." if small else
                  " 모든 부품이 JLC3DP의 최소 부품 크기(5 × 5 × 5 또는 10 × 2 × 2)를 넘는다.")
    hw_rows = "".join(f"<tr><td>{ctx.text(h['item'])}</td><td class=\"num\">{ctx.text(h['qty'])}</td>"
                      f"<td>{ctx.text(h['spec'])}</td><td>{ctx.text(h['decide'])}</td></tr>" for h in s["hardware"])
    hardware = ('<div class="tbl mid"><table><thead><tr><th>구매품</th><th>수량</th><th>규격·후보</th><th>정할 것</th></tr></thead>'
                f"<tbody>{hw_rows}</tbody></table></div>")
    tools = f'<p class="note">{ctx.text(s["tools"])}</p>' if s.get("tools") else ""
    return (sec_open(s, ctx) + f'<div class="stack">{printed}<p class="note">{auto_note}</p>{hardware}{tools}</div></section>')


def diagram_block(ctx, item):
    figs = ""
    for gid in item.get("diagrams", []):
        for d in ctx.diagrams[gid]:
            cap = html.escape(d["caption"])
            wide = f' class="{"wide" if d["wide"] else "big"}"' if d["wide"] or d["width"] > 300 else ""
            figs += (f'<figure{wide}><a href="{d["path"]}"><img src="{d["path"]}" width="{d["width"]}" '
                     f'height="{d["height"]}" loading="lazy" alt="{cap}"></a><figcaption>{cap}</figcaption></figure>')
    return f'<div class="diagrams">{figs}</div>' if figs else ""


def step_li(ctx, st, n, group, checkbox=True):
    head = f"<h3>{ctx.text(st['title'])}</h3>"
    if checkbox:
        head += f'<label class="tick"><input type="checkbox" id="as-{st["id"]}"> 완료</label>'
    body = body_block(ctx, st) + lines_block(ctx, st.get("check"), st.get("fix"))
    if st.get("render"):
        inner = (f'<div class="sgrid fig"><div class="sbody">{body}</div>'
                 f'{figure(ctx, st["render"], st.get("caption"), st.get("alt"))}</div>')
    else:
        inner = body
    inner += diagram_block(ctx, st)
    return (f'<li class="step"><span class="no">{n:02d}</span><div class="sbody">'
            f'<div class="shead">{head}</div>{inner}</div></li>')


def rows_block(ctx, rows):
    """Label/content rows of a step: [(css class, label, html)]."""
    out = "".join(f'<div class="{cls}"><dt>{lab}</dt><dd>{val}</dd></div>' for cls, lab, val in rows if val)
    return f'<dl class="rows">{out}</dl>' if out else ""


def used_parts(ctx, step):
    """What to lay out for a step: finished assemblies first, then the new parts with their numbers."""
    left = list(step.get("moves", []))
    items = []
    for joined in ctx.interactive["assemblies"]:
        if set(joined["parts"]) <= set(left):
            items.append(html.escape(joined["label"]))
            left = [p for p in left if p not in joined["parts"]]

    def named(pid):
        count = ctx.quantity[pid]
        return html.escape(ctx.part_labels[pid]) + (f' <b class="qty">{count}개</b>' if count else "")
    items += [named(p) for p in left]
    items += [f'<span class="new">{named(p)}</span>' for p in step.get("adds", [])]
    items += [ctx.text(x) for x in step.get("extras", [])]
    return "".join(f"<li>{x}</li>" for x in items)


def step_card(ctx, st):
    """One work step: parts and tools, what to do, check, what if it fails, figures."""
    chips = f'<span class="place">{html.escape(st["place"])}에서</span>'
    if st["order"] == 1:
        chips += '<span class="place first">주문 1 부품으로 먼저 해 볼 수 있다</span>'
    parts = used_parts(ctx, st)
    trial = "".join(f"<li><b>{ctx.text(k)}</b> {ctx.text(v)}</li>" for k, v in st.get("trial", []))
    todo = "".join(f"<li>{ctx.text(x)}</li>" for x in st["do"])
    title = ctx.text(st["title"])
    picture = ""
    if f'st-{st["id"]}' in ctx.sizes:
        w, h = ctx.sizes[f'st-{st["id"]}']
        picture = (f'<img class="still" src="img/st-{st["id"]}.jpg" width="{w}" height="{h}" loading="lazy" '
                   f'alt="{title}: 이번 단계의 부품이 주황색">')
    return (f'<article class="card" id="step-{st["id"]}" data-n="{st["n"]}">'
            f'<header><p class="phase">{ctx.text(st["phase"])}</p><h2><span class="no">{st["n"]}</span>{title}</h2>'
            f'<p class="places">{chips}<label class="tick"><input type="checkbox" value="{st["id"]}"> 완료</label></p></header>'
            + picture
            + (f'<div class="callout"><p>{ctx.text(st["caution"])}</p></div>' if st.get("caution") else "")
            + rows_block(ctx, [("have", "준비", f'<ul class="parts">{parts}</ul>' if parts else ""),
                               ("have", "도구", html.escape(", ".join(st.get("tools", []))))])
            + f'<ol class="todo">{todo}</ol>'
            + diagram_block(ctx, st)
            + rows_block(ctx, [("good", "확인", ctx.text(st.get("check"))), ("fix", "안 되면", ctx.text(st.get("fix"))),
                               ("open", "미확인 값", f"<ul>{trial}</ul>" if trial else "")])
            + "</article>")


def s_start(s, ctx):
    """The opening card: the way from the first order to the finished keyboard and the values that may still change."""
    flow = "".join(f'<li><b class="k">{ctx.text(f["k"])}</b><div><h3>{ctx.text(f["title"])}</h3><p>{ctx.text(f["text"])}</p>'
                   f'<a href="{f["link"][0]}">{ctx.text(f["link"][1])}</a></div></li>' for f in s["flow"])
    pending = "".join(f'<li><a href="#step-{st["id"]}">{st["n"]}단계</a> '
                      + ", ".join(f"<b>{ctx.text(k)}</b> {ctx.text(v)}" for k, v in st["trial"]) + "</li>"
                      for st in ctx.steps if st.get("trial"))
    names = "".join(f"<div><dt>{ctx.text(k)}</dt><dd>{ctx.text(v)}</dd></div>" for k, v in s["names"])
    tools = list(dict.fromkeys(t for st in ctx.steps for t in st.get("tools", [])))
    return (f'<article class="card" id="start" data-n="0"><header><h2>{ctx.text(s["title"])}</h2></header>'
            f'<p>{ctx.text(s["intro"])}</p><ol class="flow">{flow}</ol>'
            f'<h3>부품 이름</h3><dl class="rows names">{names}</dl>'
            f'<h3>도구</h3><p>{html.escape(", ".join(tools))}</p>'
            f'<h3>{ctx.text(s["pending_title"])}</h3><p>{ctx.text(s["pending_intro"])}</p><ul class="pending">{pending}</ul></article>')


def s_assembly(s, ctx):
    return "".join(step_card(ctx, st) for st in ctx.steps)


def step_list(ctx, s):
    out, n = "", 0
    for ph in s["phases"]:
        items = ""
        for st in ph["steps"]:
            n += 1
            items += f'<li><a href="#step-{st["id"]}" data-n="{n}"><span>{n}</span>{ctx.text(st["title"])}</a></li>'
        out += f'<li class="ph">{ctx.text(ph["title"])}<ol>{items}</ol></li>'
    return f'<ol id="step-list"><li><a href="#start" data-n="0"><span>0</span>시작 전에</a></li>{out}</ol>'


def step_panel(spec, ctx):
    """The text beside the 3D view: every step is in the page; steps.js shows one at a time."""
    start = next(s for s in spec["sections"] if s["type"] == "start")
    steps = next(s for s in spec["sections"] if s["type"] == "assembly")
    return f"""<div class="panel" id="step-panel">
  <details class="list-box" id="step-list-box"><summary><b id="step-now">시작 전에</b><span class="meter"><i id="step-meter"></i></span><span id="step-progress">완료 0 / {len(ctx.steps)}</span><span class="all">단계 목록</span></summary>
    {step_list(ctx, steps)}
    <p class="list-foot"><button type="button" class="reset" id="step-reset">완료 표시 지우기</button><button type="button" class="reset" id="btn-print">모든 단계 인쇄</button></p>
    <p class="keys">키보드: ← → 단계 이동 · D 완료 표시 · Space 움직임 다시 보기</p>
  </details>
  <div class="cards" id="step-cards">{s_start(start, ctx)}{s_assembly(steps, ctx)}</div>
  <div class="turn"><button type="button" id="step-prev">← 이전</button><button type="button" id="step-next" class="go">다음</button></div>
</div>"""


def s_steps(s, ctx):
    lis = ""
    for i, st in enumerate(s["steps"], 1):
        lis += step_li(ctx, dict(st, id=f"{s['id']}-{i}"), i, None, checkbox=False)
    intro = f'<p class="note">{ctx.text(s["intro"])}</p>' if s.get("intro") else ""
    return sec_open(s, ctx) + f'<div class="stack">{intro}<ol class="steps">{lis}</ol></div></section>'


def label_cells(page):
    """Give every table cell the name of its column: on a phone each row becomes a card with those names (motion.css)."""
    def table(m):
        names = [tag_strip(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", m[0], re.S)]

        def row(r):
            column = iter(names)
            return re.sub(r"<td", lambda _: f'<td data-label="{html.escape(next(column))}"', r[0])
        return re.sub(r"<tr><td.*?</tr>", row, m[0], flags=re.S)
    return re.sub(r"<table.*?</table>", table, page, flags=re.S)


def s_table(s, ctx):
    head = "".join(f"<th>{ctx.text(c)}</th>" for c in s["columns"])
    rows = ""
    for r in s["rows"]:
        cells = []
        for c in r:
            if isinstance(c, dict) and "tone" in c:
                cells.append(f"<td>{pill(c['tone'], ctx.text(c['text']))}</td>")
            elif isinstance(c, dict) and "pill" in c:
                cells.append(f"<td><b>{ctx.text(c['text'])}</b><br>{pill(c['pill']['tone'], ctx.text(c['pill']['text']))}</td>")
            elif isinstance(c, dict):
                todo = "".join(f"<li>{ctx.text(x)}</li>" for x in c["do"])
                cells.append(f'<td class="how"><ol>{todo}</ol>{diagram_block(ctx, c)}</td>')
            else:
                cells.append(f"<td>{ctx.text(c)}</td>")
        rows += "<tr>" + "".join(cells) + "</tr>"
    intro = f'<p class="note">{ctx.text(s["intro"])}</p>' if s.get("intro") else ""
    intro += diagram_block(ctx, s)
    if s.get("rules"):
        intro += '<ul class="rules">' + "".join(f"<li>{ctx.text(x)}</li>" for x in s["rules"]) + "</ul>"
    cls = s.get("width", "mid")
    return (sec_open(s, ctx) + f'<div class="stack">{intro}<div class="tbl {cls}"><table><thead><tr>{head}</tr></thead>'
            f"<tbody>{rows}</tbody></table></div></div></section>")


def s_measurements(s, ctx):
    cards = ""
    for r in ctx.mrows:
        mid = r["id"]
        name = s.get("names", {}).get(mid) or html.escape(r["항목"][:18])
        if mid in s.get("pills", {}):
            tone, text = s["pills"][mid]
        elif r["실측값"].strip():
            tone, text = "warn", "1차 기록"
        elif "생략" in r["상태"]:
            tone, text = "ok", html.escape(r["상태"])
        else:
            tone, text = "wait", html.escape(r["상태"] or "미확정")
        cards += f'<div class="m"><span class="id">{mid}</span><span class="nm">{ctx.text(name)}</span>{pill(tone, ctx.text(text))}</div>'
    note = f'<p class="note">{ctx.text(s["note"])}</p>' if s.get("note") else ""
    return sec_open(s, ctx) + f'<div class="stack">{note}<div class="mgrid" aria-label="실측 항목">{cards}</div></div></section>'


def s_log(s, ctx):
    def ul(items, rejected=False):
        cls = ' class="x"' if rejected else ""
        return ('<ul class="log">' + "".join(
            f'<li{cls}><span class="d">{ctx.text(i.get("date", "버린 안"))}</span><span><b>{ctx.text(i["title"])}</b> {ctx.text(i["text"])}</span></li>'
            for i in items) + "</ul>")
    return (sec_open(s, ctx) + f'<div class="figs" style="align-items:start">{ul(s["decisions"])}'
            f'{ul(s.get("rejected", []), True)}</div></section>')


def s_diagrams(s, ctx):
    return sec_open(s, ctx) + diagram_block(ctx, s) + "</section>"


SECTIONS = {"summary": s_summary, "structure": s_structure, "fit": s_fit, "issues": s_issues, "parts": s_parts,
            "steps": s_steps, "table": s_table, "measurements": s_measurements,
            "log": s_log, "diagrams": s_diagrams}


# ---------------------------------------------------------------- page
def build_page(spec, ctx, model_name, model_sha, n_renders):
    pg = spec["page"]
    ev = ctx.ev
    errors = sum(1 for t in ev["timeline"] if t.get("error"))
    warnings = sum(1 for t in ev["timeline"] if t.get("warning"))
    dof_ok = all(s.get("dof") == 0 for s in ev["sketches"])
    body = label_cells("".join(SECTIONS[s["type"]](s, ctx) for s in spec["sections"] if s["type"] in SECTIONS))
    stamp = datetime.date.today().isoformat()
    auto_foot = (f"모델 <code>{html.escape(model_name)}</code>(SHA-256 {model_sha[:12]}): 바디 {ev['body_count']}, "
                 f"피처 {len(ev['timeline'])}, 스케치 {len(ev['sketches'])}{'개 모두 dof 0' if dof_ok else ''}, "
                 f"타임라인 오류 {errors}, 경고 {warnings}. 렌더 {n_renders}장·SVG·GLB는 CAD에서 자동 생성({stamp}).")
    foot = "".join(f"<p>{ctx.text(p)}</p>" for p in spec.get("footer", [])) + f"<p>{auto_foot}</p>"
    robots = '<meta name="robots" content="noindex, nofollow">\n' if pg.get("noindex") else ""
    css = (HERE / "assets" / "guide.css").read_text(encoding="utf-8")
    start = (HERE / "assets" / "start.js").read_text(encoding="utf-8")
    fallback_hero = f'img/{pg["hero"]}.png' if pg.get("hero") and pg["hero"] in ctx.sizes else ''
    stage = assembly.markup(ctx.interactive, fallback_hero=fallback_hero)
    links = "".join(f'<a href="#{s["id"]}">{ctx.text(s["title"])}</a>' for s in spec["sections"] if s["type"] in SECTIONS)
    return f"""<!doctype html>
<html lang="ko" data-theme="light" data-store="{html.escape(pg.get('store_key', '46es-guide'))}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{html.escape(pg['title'])}</title>
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='4' fill='%23F2EEE6'/><rect x='3' y='3' width='26' height='26' rx='2' fill='none' stroke='%23E8612C' stroke-width='2.5'/><text x='16' y='21' text-anchor='middle' font-family='monospace' font-size='13' font-weight='700' fill='%231E1E1E'>46</text></svg>">
<meta name="description" content="{html.escape(pg['description'])}">
{robots}{FONTS}
<style>
{css}</style>
<link rel="stylesheet" href="motion/motion.css">
</head>
<body class="motion-page" data-mode="steps" data-step="0">
<header class="top">
  <h1>{html.escape(pg['h1'])}</h1>
  <span class="state">{html.escape(pg['status_badge'])}</span>
  <div class="tabs" role="group" aria-label="보기"><button type="button" data-open="steps" aria-pressed="true">조립 단계</button><button type="button" data-open="overview" aria-pressed="false">전체 과정 {int(ctx.interactive['duration_sec'])}초</button></div>
  <nav aria-label="자료">{links}</nav>
</header>
<main id="work" class="work">
{stage}
{step_panel(spec, ctx)}
</main>
<div class="docs wrap">
  {body}
  <footer class="ref-foot">{foot}</footer>
</div>
<dialog id="figure-box"><button type="button" class="close" aria-label="닫기">닫기</button><div class="scroll"><img id="figure-img" alt=""></div><p id="figure-cap"></p></dialog>
<noscript><style>.cards .card{{display:block!important}}.turn,.list-box .meter,#motion-stage{{display:none!important}}</style></noscript>
<script type="module" src="motion/steps.js"></script>
<script type="module">
{start}</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec", default="guide_v5.json")
    ap.add_argument("--out", help="output directory (default: out, or out_assembly_review in assembly-only mode)")
    ap.add_argument("--cli", default=str(DEFAULT_CLI))
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--skip-renders", action="store_true", help="use cached renders only, fail if one is missing")
    ap.add_argument("--only", default="", help="comma-separated render ids to (re)build; others must be cached")
    ap.add_argument("--clean-img", action="store_true", help="delete PNGs in OUT/img that this build does not use")
    ap.add_argument("--assembly-only", action="store_true", help="build a local assembly review without the static CAD snapshots")
    a = ap.parse_args()

    spec_path = (HERE / a.spec).resolve() if not Path(a.spec).is_absolute() else Path(a.spec)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    base = spec_path.parent
    model = (base / spec["model"]).resolve()
    out = HERE / (a.out or ("out_assembly_review" if a.assembly_only else "out"))
    cli = Path(a.cli)
    if not model.exists():
        die(f"model not found: {model}")
    if not cli.exists():
        die(f"SolidCraft CLI not found: {cli} (use --cli)")

    model_sha = file_sha256(model)
    if spec.get('reference_manifest'):
        manifest_path = (base / spec['reference_manifest']).resolve()
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        reference_root = manifest_path.parent
        generator = manifest['generator']
        inputs = [(reference_root / manifest['source'], 'source_sha'),
                  (reference_root / 'measurements/2026-11-04T111846Z.json', 'measurement_sha'),
                  (reference_root.parent / generator, 'generator_sha'),
                  (model, 'output_sha')]
        if any(file_sha256(path) != manifest[key] for path, key in inputs):
            die(f'assembly reference is stale; run python {generator} first')
    ev = model_eval(cli, model, model_sha)
    names = [b["name"] for b in ev["bodies"]]
    groups = spec.get("groups", {})
    ctx = Ctx(spec, ev, names, groups)
    ctx.mrows = measurements((base / spec["measurements"]).resolve())

    ctx.interactive = json.loads((base / spec["interactive"]).read_text(encoding="utf-8"))
    renders = [] if a.assembly_only else spec["renders"] + step_renders(spec, ctx.interactive, ctx, step_bodies(spec, ctx))
    looks = body_looks(model) if renders else {}
    ids = [r["id"] for r in renders]
    if len(set(ids)) != len(ids):
        die("duplicate render ids")
    only = {x for x in a.only.split(",") if x}
    defaults = spec.get("render_defaults", {"camera": "iso", "size": [1400, 620]})
    unknown = only - set(ids)
    if unknown:
        die(f"--only: unknown render ids {sorted(unknown)}")
    results = {}
    for r in renders:
        ctx.sizes[r["id"]] = r.get("size", defaults["size"])
    with cf.ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        futs = {}
        for r in renders:
            cached_only = a.skip_renders or bool(only and r["id"] not in only)
            futs[ex.submit(render_job, cli, model, looks, r, names, groups, spec["cameras"], defaults,
                           cached_only)] = r["id"]
        fresh = 0
        for f in cf.as_completed(futs):
            rid, png, made = f.result()
            results[rid] = png
            fresh += made
            print(f"render {rid}: {'new' if made else 'cached'}", flush=True)

    img = out / "img"
    img.mkdir(parents=True, exist_ok=True)
    for rid, png in results.items():
        if rid.startswith("st-"):          # stills of the steps: small files, only for print and for browsers without WebGL
            Image.open(png).convert("RGB").save(img / f"{rid}.jpg", quality=82, optimize=True)
        else:
            shutil.copyfile(png, img / f"{rid}.png")
    if a.clean_img:
        for p in [*img.glob("*.png"), *img.glob("*.jpg")]:
            if p.stem not in results:
                p.unlink()
                print(f"removed unused {p.name}")
    ctx.diagrams = diagrams.build(out, ctx)
    for section in spec["sections"]:
        for gid in section.get("diagrams", []):
            if gid not in ctx.diagrams:
                die(f"section {section['id']}: unknown diagram {gid}")
        for st in [s for ph in section.get("phases", []) for s in ph["steps"]] + section.get("steps", []):
            unknown = set(st.get("diagrams", [])) - set(ctx.diagrams)
            if unknown:
                die(f"step {st.get('id', st.get('title'))}: unknown diagrams {sorted(unknown)}")
    assembly.prepare(ctx, base, out, cli, model, model_sha, CACHE, expand, run, die,
                     assembly_only=a.assembly_only)
    page_spec = spec
    if a.assembly_only:
        page_spec = dict(spec, page=dict(spec['page'], hero=None, noindex=True))
    page = build_page(page_spec, ctx, model.name, model_sha, len(results))
    (out / "index.html").write_text(page, encoding="utf-8", newline="\n")
    print(f"wrote {out / 'index.html'} ({len(page.encode('utf-8'))} bytes), {len(results)} images, {fresh} rendered now")


if __name__ == "__main__":
    main()
