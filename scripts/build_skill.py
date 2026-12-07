#!/usr/bin/env python3
"""Build the lean, self-contained skill (dist/hooimgedit-skill.zip) for hosts that scan uploaded skills.

The lean build has no web server, no network code, no subprocess and no model download: it takes the AI's manifest
(positions + wording) and builds an HTML editor page or a PNG. Functions are copied from the full code by name,
so the two cannot drift apart."""
import ast
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT/'build'/'hooimgedit'
PKG = ROOT/'hooimgedit'


def pick(path, names):
    src = path.read_text()
    tree = ast.parse(src)
    found = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names:
            found[node.name] = ast.get_source_segment(src, node)
        elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in node.targets):
            found[node.targets[0].id] = ast.get_source_segment(src, node)
    missing = set(names)-set(found)
    if missing:
        sys.exit(f'build: {path.name} lacks {sorted(missing)}')
    return '\n\n\n'.join(found[n] for n in names)


def sub(text, old, new):
    if old not in text:
        sys.exit('build: expected text not found: '+old[:60])
    return text.replace(old, new, 1)


def main():
    if OUT.parent.exists():
        shutil.rmtree(OUT.parent)
    (OUT/'hooimgedit').mkdir(parents=True)
    pkg = OUT/'hooimgedit'
    (pkg/'__init__.py').write_text('')
    shutil.copy(PKG/'standalone.py', pkg/'standalone.py')
    shutil.copytree(PKG/'web', pkg/'web')

    rec = (PKG/'recompose.py').read_text()
    rec = sub(rec, 'import urllib.request\n', '')
    start = rec.index('    path.parent.mkdir(parents=True, exist_ok=True)\n    with urllib.request.urlopen')
    end = rec.index('    return path\n', start)
    rec = rec[:start]+"    return None   # lean build: no download; put silueta.onnx in <data>/models to enable the cut-out prior\n"+rec[end+len('    return path\n'):]
    rec = rec.replace('pip install onnxruntime to enable it.', 'Add the model file to enable it.')
    (pkg/'recompose.py').write_text(rec)

    ren = (PKG/'render.py').read_text()
    ren = sub(ren, 'import subprocess\n', '')
    a = ren.index("    if shutil.which('fc-match'):")
    b = ren.index('    for path in FALLBACK_FONTS:', a)
    ren = ren[:a]+ren[b:]
    (pkg/'render.py').write_text(ren)

    svc = ('"""Lean command line: build an HTML editor page or a PNG from a picture and the manifest your AI wrote."""\n'
           'import argparse, hashlib, json, os, sys, tempfile, threading, time\nfrom pathlib import Path\n\n'
           "ROOT = Path(__file__).resolve().parent\n"
           "DATA = Path(os.environ.get('HOOIMGEDIT_DATA', Path.home()/'.local/share/hooimgedit')).resolve()\n"
           'LOCK = threading.RLock()\n\n\n'
           + pick(PKG/'service.py', ['write_json', 'doc_path', 'read_doc', 'export_document', 'layers_poster', 'recompose_poster'])
           + '\n\n\n'
           + pick(PKG/'remote.py', ['_nums', 'check_shapes', 'SCALE_KEYS', '_scale', 'scale_manifest'])
           + '\n\n\n' + (ROOT/'scripts'/'lite_main.py').read_text())
    (pkg/'service.py').write_text(svc)

    shutil.copy(ROOT/'skill-lite'/'SKILL.src.md', OUT/'SKILL.md')
    shutil.copy(ROOT/'LICENSE', OUT/'LICENSE')
    shutil.rmtree(OUT/'hooimgedit', ignore_errors=True)      # the installed skill is instructions only: all work happens in the connector
    for p in OUT.rglob('__pycache__'):
        shutil.rmtree(p)
    sys.path.insert(0, str(ROOT))
    from hooimgedit.standalone import standalone_html
    site = ROOT/'docs'/'editor'
    site.mkdir(parents=True, exist_ok=True)
    (site/'index.html').write_text(standalone_html(None), encoding='utf-8')
    # the folder agents install from the repository (npx skills add / gh skill install): a self-contained copy of the lean skill
    installable = ROOT/'skills'/'hooimgedit'
    if installable.exists():
        shutil.rmtree(installable)
    shutil.copytree(OUT, installable)
    zip_path = ROOT/'dist'/'hooimgedit-skill.zip'
    zip_path.parent.mkdir(exist_ok=True)
    zip_path.unlink(missing_ok=True)
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(OUT.rglob('*')):
            if f.is_file():
                z.write(f, Path('hooimgedit')/f.relative_to(OUT))
    bad = re.compile(r'subprocess|urllib|http\.server|socket|os\.system|eval\(|exec\(|curl|webbrowser|pip install')
    for f in OUT.rglob('*.py'):
        for n, line in enumerate(f.read_text().splitlines(), 1):
            if bad.search(line):
                print(f'note: {f.relative_to(OUT)}:{n}: {line.strip()[:90]}')
    print('built', zip_path, zip_path.stat().st_size, 'bytes')


main()
