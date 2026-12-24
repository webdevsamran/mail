#!/usr/bin/env python3
"""red.py <png>: the middle of the red answer in a picture of a question, as
`x y`, or nothing where there is none."""
import sys
from PIL import Image

picture = Image.open(sys.argv[1]).convert("RGB")
width, height = picture.size
pixels = picture.load()
# Behind a question the page is dimmed, in the light theme this runs in. Without
# that the red belongs to somebody's picture or to a mark.
if max(pixels[3, height // 2]) > 215:
    sys.exit()
places = [
    (x, y)
    for y in range(height // 8, height * 7 // 8)
    for x in range(0, width)
    if pixels[x, y][0] > 150 and pixels[x, y][1] < 60 and pixels[x, y][2] < 75
]
if len(places) > 200:
    across, down = zip(*places)
    print((min(across) + max(across)) // 2, (min(down) + max(down)) // 2)
