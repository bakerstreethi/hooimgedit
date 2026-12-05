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
