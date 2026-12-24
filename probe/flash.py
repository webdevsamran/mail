# flash.py FILM.mp4 OUT.png OPEN.png CLOSED.png: whether the keyboard shows in any picture of the film. OPEN and CLOSED are the
# screen with it and without it. OUT gets the film's middle column at every sixtieth of a second, side by side, and OUT with
# -most the picture that has the most of the keyboard.
import sys
from collections import Counter

import av
from PIL import Image

film, out, open_, closed = sys.argv[1:5]
there, away = (Image.open(p).convert("RGB") for p in (open_, closed))
wide, high = there.size
SMALL = (wide // 6, high // 6)
a, b = there.resize(SMALL, Image.NEAREST), away.resize(SMALL, Image.NEAREST)


def differs(y):
    row = [sum(abs(m - n) for m, n in zip(a.getpixel((x, y)), b.getpixel((x, y)))) > 30 for x in range(SMALL[0])]
    return sum(row) / len(row)


# The keyboard's part of the screen: from the first of the rows that differ almost whole, to their end.
rows = [y for y in range(SMALL[1] // 3, SMALL[1]) if differs(y) > 0.6]
top, end = rows[0], rows[-1]
place = (0, top, SMALL[0], end)
ground, _ = Counter(a.crop(place).getdata()).most_common(1)[0]


def share(image):
    part = image.crop(place).getdata()
    return sum(all(abs(m - n) <= 10 for m, n in zip(p, ground)) for p in part) / len(part)


full, without = share(a), share(b)
times, columns, shares, most = [], [], [], (0.0, None, 0.0)
with av.open(film) as f:
    for picture in f.decode(video=0):
        image = picture.to_image()
        small = image.resize(SMALL, Image.NEAREST)
        s = share(small)
        if s > most[0]:
            most = (s, image, float(picture.time))
        shares.append(s)
        times.append(float(picture.time))
        columns.append(image.crop((image.width // 2, 0, image.width // 2 + 1, image.height)))
strip, i = Image.new("RGB", (int(times[-1] * 60) + 1, columns[0].height)), 0
for n in range(strip.width):
    while i + 1 < len(times) and times[i + 1] <= n / 60:
        i += 1
    strip.paste(columns[i], (n, 0))
strip.save(out)
if most[1]:
    most[1].save(out.replace(".png", "-most.png"))
limit = without + (full - without) * 0.3
shows = [t for t, s in zip(times, shares) if s > limit]
print(f"   the keyboard is from {top * 6} to {end * 6}, its color {ground} has {full:.0%} of that with it and {without:.0%} without")
print(f"   {len(times)} pictures in {times[-1]:.2f} s, at most {most[0]:.0%} at {most[2]:.2f} s, "
      + (f"THE KEYBOARD SHOWS in {len(shows)}, from {shows[0]:.2f} to {shows[-1]:.2f} s" if shows else "none shows the keyboard"))
sys.exit(1 if shows else 0)
