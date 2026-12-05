#!/bin/sh
# Build dist/hooimgedit-skill.zip: a self-contained skill folder (for Claude.ai: Settings > Capabilities > Skills > upload)
set -e
cd "$(dirname "$0")"
rm -rf /tmp/skillbuild && mkdir -p /tmp/skillbuild/hooimgedit dist
cp -r SKILL.md hoo.py LICENSE hooimgedit /tmp/skillbuild/hooimgedit/
find /tmp/skillbuild -name __pycache__ -prune -exec rm -rf {} \;
rm -f dist/hooimgedit-skill.zip
(cd /tmp/skillbuild && zip -qr "$OLDPWD/dist/hooimgedit-skill.zip" hooimgedit)
unzip -l dist/hooimgedit-skill.zip | tail -1
