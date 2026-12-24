# film.py FILM.mp4 OUT.png SCALE "X0 Y0 X1 Y1": the film's middle column at every sixtieth of a second, side by side, and how
# long after the keyboard's keys the composer's bar with Send is in its place. SCALE is what 1000 of the app's pixels are on the
# screen, and the last four are where the keyboard is in the end.
import sys

import av
from PIL import Image

film, out, scale = sys.argv[1], sys.argv[2], int(sys.argv[3]) / 1000
_, top, _, end = (int(n) for n in sys.argv[4].split())
times, columns = [], []
with av.open(film) as f:
    for picture in f.decode(video=0):
        image = picture.to_image()
        columns.append(image.crop((image.width // 2, 0, image.width // 2 + 1, image.height)))
        times.append(float(picture.time))
high = columns[0].height


def part(column, a, b):
    return [column.getpixel((0, y)) for y in range(int(a), int(b), 2)]


def settled(a, b):
    """Since when the column looks there as it does in the end."""
    want, since = part(columns[-1], a, b), None
    for time, column in zip(times, columns):
        apart = sum(abs(m - n) for p, q in zip(part(column, a, b), want) for m, n in zip(p, q)) / 3 / len(want)
        if apart > 3:
            since = None
        elif since is None:
            since = time
    return since


keys = settled(top + 60 * scale, min(end, high) - 10 * scale)
bar = settled(top - 48 * scale, top - 6 * scale)
print(f"   {len(columns)} pictures in {times[-1]:.2f} s, the keys are in place at {keys:.2f} s, the bar with Send at {bar:.2f} s, {bar - keys:+.2f} s")
strip, i = Image.new("RGB", (int(times[-1] * 60) + 1, high)), 0
for n in range(strip.width):
    while i + 1 < len(times) and times[i + 1] <= n / 60:
        i += 1
    strip.paste(columns[i], (n, 0))
strip.save(out)
