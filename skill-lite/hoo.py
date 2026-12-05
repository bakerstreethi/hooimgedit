#!/usr/bin/env python3
"""Run from the skill folder: python3 hoo.py page poster.png manifest.json"""
import importlib.util
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
missing = [pip for mod, pip in {'numpy': 'numpy', 'cv2': 'opencv-python-headless', 'PIL': 'Pillow'}.items() if importlib.util.find_spec(mod) is None]
if missing:
    sys.exit('Missing Python libraries: ' + ', '.join(missing))
from hooimgedit.service import main
sys.exit(main())
