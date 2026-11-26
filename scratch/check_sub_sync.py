import wave
from pathlib import Path

# Calculate exact cumulative offsets
offsets = []
current = 0.0
pause = 0.400 # note: radio cut used 0.400s pause!

for i in range(1, 10):
    wpath = Path("outputs/narration") / f"scene_{i:02d}.wav"
    with wave.open(str(wpath), 'rb') as wf:
        dur = wf.getnframes() / wf.getframerate()
    offsets.append((i, current, current + dur, dur))
    current += dur + pause

print("=== SCENE DIALOGUE OFFSETS WITH 0.400s PAUSE ===")
for sc, start, end, dur in offsets:
    print(f"scene_{sc:02d}: start={start:.3f}s, end={end:.3f}s (dur={dur:.3f}s)")
print(f"Total after scene 9: {offsets[-1][2]:.3f}s")
print(f"End card start: {offsets[-1][2] + pause:.3f}s")
