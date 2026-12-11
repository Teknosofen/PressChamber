# =============================================================================
# crop.py - cut the UI panels out of the full-page screenshots
# =============================================================================
#
# usage:  python tools/slides/crop.py [shotsDir]
#           shotsDir = folder with <mode>_full.png and <mode>_rects.json made by
#                      capture.js (default: tools/slides/shots)
#
# For the "sensor" run (the only one) it writes one PNG per UI region:
#   <mode>_header.png, _stage.png (video + overlay), _readout.png, _session.png,
#   _sensor.png, _camera.png, _calibration.png, _overlay.png, _export.png,
#   _controls.png (action row: record, mark event, snapshot, CSV, clear)
#
# It also renders docs/wiring.svg to wiring.png with headless Edge
# (2x, 2400 x 1440 px), for the hardware slide.
#
# Needs Pillow (pip install pillow) and Edge (or set the EDGE variable).
# =============================================================================

import json
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent          # tools/slides
REPO = HERE.parent.parent                       # repository root
SHOTS = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / 'shots'
EDGE = os.environ.get('EDGE', r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')

S = 1.5        # PNG pixels per CSS pixel (deviceScaleFactor used by capture.js)
PAD = 8        # margin around each region, CSS px, so borders/shadows are not cut off
PAD_RIGHT = 14 # extra right margin: some controls (dropdowns) stick out past their section box


def crop_regions(mode):
    """Cut every region listed in <mode>_rects.json out of <mode>_full.png."""
    im = Image.open(SHOTS / f'{mode}_full.png')
    r = json.loads((SHOTS / f'{mode}_rects.json').read_text())

    def crop(name, rect):
        # rect = [left, top, width, height] in CSS px -> padded box in PNG px,
        # clamped to the image so a region at the edge never fails.
        x, y, w, h = rect
        box = (max(0, int((x - PAD) * S)), max(0, int((y - PAD) * S)),
               min(im.width, int((x + w + PAD + PAD_RIGHT) * S)), min(im.height, int((y + h + PAD) * S)))
        im.crop(box).save(SHOTS / f'{mode}_{name}.png')

    for k in ['header', 'stage', 'readout', 'session', 'sensor', 'camera', 'calibration', 'overlay', 'export']:
        crop(k, r[k])
    # The action row holds record, Mark event, snapshot, CSV and clear.
    crop('controls', r['actions'])


def render_wiring():
    """Render the wiring SVG to wiring.png with headless Edge (its own throw-away profile)."""
    svg = REPO / 'docs' / 'wiring.svg'
    subprocess.run([EDGE, '--headless=new', '--disable-gpu', '--hide-scrollbars',
                    '--user-data-dir=' + str(SHOTS / 'profile_svg'),
                    '--force-device-scale-factor=2',     # 2x for a sharp picture on the slide
                    '--window-size=1200,720',            # = the SVG's width/height attributes
                    '--screenshot=' + str(SHOTS / 'wiring.png'), svg.as_uri()],
                   check=True, capture_output=True)


if __name__ == '__main__':
    crop_regions('sensor')        # the only capture mode (no simulator since 1.1.0)
    render_wiring()
    print('panels and wiring.png written to', SHOTS)
