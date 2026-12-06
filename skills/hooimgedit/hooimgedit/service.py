"""Lean command line: build an HTML editor page or a PNG from a picture and the manifest your AI wrote."""
import argparse, hashlib, json, os, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('HOOIMGEDIT_DATA', Path.home()/'.local/share/hooimgedit')).resolve()
LOCK = threading.RLock()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with LOCK:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as output:
            json.dump(value, output, ensure_ascii=False)
            temp = Path(output.name)
        temp.replace(path)


def doc_path(identifier):
    if not isinstance(identifier, str) or len(identifier) != 24 or any(c not in '0123456789abcdef' for c in identifier):
        raise ValueError('Invalid document ID')
    return DATA / (identifier+'.json')


def read_doc(identifier):
    return json.loads(doc_path(identifier).read_text())


def export_document(doc, output=None, overwrite=False):
    """Render the document headlessly; default location is <data>/exports, never a model-chosen path."""
    from .render import render_document
    png, warnings = render_document(doc)
    if output is None:
        path = DATA/'exports'/f"{doc['id']}-r{doc['revision']}.png"
    else:
        path = Path(output).expanduser().resolve()
        if path.suffix.lower() != '.png':
            raise ValueError('Output must be a .png file')
        if not path.parent.is_dir():
            raise ValueError(f'Folder does not exist: {path.parent}')
        if path.exists() and not overwrite:
            raise ValueError(f'{path} already exists; choose another name or allow overwrite')
    path.parent.mkdir(parents=True, exist_ok=True)
    with LOCK:
        path.write_bytes(png)
    return {'path': str(path), 'revision': doc['revision'], 'source': 'headless', 'warnings': warnings}


def layers_poster(path, manifest, lite=False, save=True):
    """Same manifest as recompose_poster, but written as an editable layer document for the browser editor.

    lite=True builds only what the finished picture needs (changed lines, photos with a new picture) and is not saved."""
    from .recompose import build_layers, normalize_manifest
    from .render import find_font
    manifest = normalize_manifest(manifest)
    source = Path(path).expanduser().resolve()
    if not source.is_file() or source.stat().st_size > 12000000:
        raise ValueError('Poster must be an existing image under 12 MB')
    document = build_layers(source, manifest, DATA, find_font, lite=lite)
    identifier = poster_id(source, manifest)
    for layer in document['layers']:
        layer['originalColor'] = layer['color']
    by_id = {layer['id']: layer for layer in document['layers']}
    for index, item in enumerate(manifest.get('texts') or []):   # a line the caller marks changed opens already retyped
        if isinstance(item, dict) and item.get('changed') and f't{index}' in by_id:
            by_id[f't{index}']['changed'] = True
    document.update(id=identifier, revision=1, updatedAt=time.time())
    if save and not lite:
        write_json(doc_path(identifier), document)
    return document


def recompose_poster(path, manifest, output=None, overwrite=False):
    """Subjects/texts/background from a manifest: cut out subjects, restyle text, optionally swap the background."""
    from .recompose import recompose
    from .render import find_font
    source = Path(path).expanduser().resolve()
    if not source.is_file() or source.stat().st_size > 12000000:
        raise ValueError('Poster must be an existing image under 12 MB')
    if not isinstance(manifest, dict):
        raise ValueError('manifest must be an object with subjects / texts / background')
    png, report = recompose(source, manifest, DATA, find_font)
    if output is None:
        output = str(DATA/'exports'/f"{source.stem}-{hashlib.sha1(png).hexdigest()[:8]}.png")
    target = Path(output).expanduser().resolve()
    if target.suffix.lower() != '.png':
        raise ValueError('Output must be a .png file')
    if target == source:
        raise ValueError('Output must differ from the input image')
    if target.exists() and not overwrite:
        raise ValueError(f'{target} already exists; choose another name or allow overwrite')
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(png)
    return {'output': str(target), **report}


def _nums(value, count=None):
    return isinstance(value, list) and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value) and (count is None or len(value) == count)


def check_shapes(manifest):
    from .recompose import normalize_manifest
    manifest = normalize_manifest(manifest)
    """Fail at call time, with a message the assistant can act on, instead of later in the person's browser."""
    paper = manifest.get('paper')
    if paper is not None:
        if _nums(paper, 4):                       # a box was given: sample its centre
            manifest['paper'] = [(paper[0]+paper[2])/2, (paper[1]+paper[3])/2]
        elif not _nums(paper, 2):
            raise ValueError('paper must be one pixel [x, y] on plain paper (not a colour and not a box)')
    for group in ('texts', 'photos', 'subjects', 'cutouts'):
        if manifest.get(group) is not None and not isinstance(manifest[group], list):
            raise ValueError(f'{group} must be a list')
    for i, item in enumerate(manifest.get('texts') or []):
        if not isinstance(item, dict) or not _nums(item.get('box'), 4):
            raise ValueError(f'texts[{i}].box must be [x0, y0, x1, y1]')
        if item.get('styleBox') is not None and not _nums(item['styleBox'], 4):
            raise ValueError(f'texts[{i}].styleBox must be [x0, y0, x1, y1]')
    for i, item in enumerate(manifest.get('photos') or []):
        poly = item.get('polygon') if isinstance(item, dict) else None
        if not isinstance(poly, list) or len(poly) < 3 or not all(_nums(pt) and len(pt) >= 2 for pt in poly):
            raise ValueError(f'photos[{i}].polygon must be a list of at least 3 points [[x, y], ...]')
        item['polygon'] = [pt[:2] for pt in poly]
    for i, item in enumerate(manifest.get('subjects') or []):
        if not isinstance(item, dict) or not _nums(item.get('box'), 4):
            raise ValueError(f'subjects[{i}].box must be [x0, y0, x1, y1]')
    for i, item in enumerate(manifest.get('cutouts') or []):
        if not isinstance(item, dict) or not _nums(item.get('box'), 4):
            raise ValueError(f'cutouts[{i}].box must be [x0, y0, x1, y1]')
    return manifest


SCALE_KEYS = {'box', 'styleBox', 'polygon', 'paper', 'exclude', 'place', 'source'}


def _scale(value, fx, fy):
    if isinstance(value, list) and value and all(isinstance(v, (int, float)) for v in value):
        return [round(v*(fx if i % 2 == 0 else fy), 1) for i, v in enumerate(value)]
    if isinstance(value, list):
        return [_scale(v, fx, fy) for v in value]
    return value


def scale_manifest(manifest, size, actual):
    """Rescale coordinates written for a picture of `size` to a picture of `actual` size."""
    if not (isinstance(size, list) and len(size) == 2 and all(isinstance(v, (int, float)) and v > 0 for v in size)):
        return manifest
    fx, fy = actual[0]/size[0], actual[1]/size[1]
    if abs(fx-1) < .005 and abs(fy-1) < .005:
        return manifest
    out = json.loads(json.dumps(manifest))
    for group in ('texts', 'photos', 'subjects', 'cutouts', 'decor'):
        for item in out.get(group) or []:
            for key in SCALE_KEYS & set(item):
                item[key] = _scale(item[key], fx, fy)
            if isinstance(item.get('image'), dict) and item['image'].get('crop'):
                item['image']['crop'] = _scale(item['image']['crop'], fx, fy)
    if 'paper' in out:
        out['paper'] = _scale(out['paper'], fx, fy)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(prog='hoo', description='Build an HTML editor page or a PNG from a poster picture and the manifest your AI wrote.')
    commands = parser.add_subparsers(dest='command', required=True)
    page = commands.add_parser('page', help='picture + manifest -> one self-contained HTML editor page')
    recompose = commands.add_parser('recompose', help='picture + manifest -> new PNG (new wording, photos, background)')
    for cmd in (page, recompose):
        cmd.add_argument('image')
        cmd.add_argument('manifest', help='JSON file or inline JSON')
        cmd.add_argument('-o', '--output')
    page.add_argument('--json', help='also write the layer document as a .json file (open it at the hosted static editor page)')
    page.add_argument('--image-size', nargs=2, type=int, metavar=('W', 'H'), help='size of the picture as the manifest coordinates see it')
    args = parser.parse_args(argv)
    DATA.mkdir(parents=True, exist_ok=True)
    try:
        text = args.manifest
        manifest = json.loads(text if text.lstrip().startswith('{') else Path(text).expanduser().read_text())
        source = Path(args.image).expanduser().resolve()
        if args.command == 'page':
            from PIL import Image
            from .standalone import standalone_html
            manifest = check_shapes(manifest)
            with Image.open(source) as picture:
                actual = list(picture.size)
            document = layers_poster(source, scale_manifest(manifest, list(args.image_size) if args.image_size else None, actual))
            target = Path(args.output or 'poster-editor.html').expanduser().resolve()
            target.write_text(standalone_html(read_doc(document['id'])), encoding='utf-8')
            result = {'output': str(target), 'bytes': target.stat().st_size, 'textLayers': len(document['layers'])}
            if args.json:
                jtarget = Path(args.json).expanduser().resolve()
                jtarget.write_text(json.dumps(read_doc(document['id']), ensure_ascii=False), encoding='utf-8')
                result['layersFile'] = str(jtarget)
        else:
            output = args.output or str(source.with_name(source.stem+'-recomposed.png'))
            result = recompose_poster(source, manifest, output, True)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as error:
        print(json.dumps({'error': str(error)}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    sys.exit(main())
