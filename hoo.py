#!/usr/bin/env python3
"""Launcher so the skill folder runs as-is: `python3 hoo.py page poster.png manifest.json`.
Nothing to pip-install except missing third-party libraries, which this script names."""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
NEEDED = {'numpy': 'numpy', 'cv2': 'opencv-python-headless', 'PIL': 'Pillow', 'pytesseract': 'pytesseract', 'pandas': 'pandas'}
missing = [pip for mod, pip in NEEDED.items() if importlib.util.find_spec(mod) is None]
if missing:
    sys.exit('HooImgEdit needs: ' + ' '.join(missing) + '\nInstall with: pip install -q ' + ' '.join(missing) + ' (add --break-system-packages if pip refuses)')
from hooimgedit.service import main
sys.exit(main())
