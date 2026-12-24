# heights.py LINES up|down: the keyboard's height in every frame the app drew while it moved, and whether a frame showed its end
# too early, which the next ones took back.
import re, sys

frames = [(float(m[1]), int(m[2])) for m in (re.match(r"\s*(\d+\.\d+).*DrawnFrame\s*: (-?\d+)", line) for line in open(sys.argv[1])) if m]
if not frames:
    sys.exit("   no frames were written down")
first = frames[0][1]
moved = [i for i in range(1, len(frames)) if frames[i][1] != frames[i - 1][1]]
if not moved:
    sys.exit(f"   the keyboard never moved in {len(frames)} frames, it is {first} high")
a, b = max(0, moved[0] - 2), min(len(frames), moved[-1] + 2)
start = frames[moved[0]][0]
print("   " + " ".join(f"{h}@{(t - start) * 1000:.0f}" for t, h in frames[a:b]))
rising = sys.argv[2] == "up"
back = [i for i in moved if (frames[i][1] < frames[i - 1][1]) == rising]
print(f"   {'WENT BACK' if back else 'smooth'}: {len(frames)} frames, {len(moved)} changes, {len(back)} of them against its way")
