import json
import wave
from pathlib import Path

sb = json.loads(Path('storyboard.json').read_text(encoding='utf-8'))

print("=== SHOTS IN STORYBOARD ===")
for i, s in enumerate(sb['shots']):
    sid = s.get('id')
    dur_planned = s.get('duration_s')
    narration_text = s.get('narration')
    sub_text = s.get('subtitles_en')
    print(f"Shot {i+1} ({sid}): planned={dur_planned}s")
    print(f"  Narration: {narration_text}")
    print(f"  Subtitles: {sub_text}")

print("\n=== NARRATION AUDIO DURATIONS ===")
total_narr_dur = 0
for i in range(1, 11):
    wname = f"scene_{i:02d}.wav"
    wpath = Path("outputs/narration") / wname
    if wpath.exists():
        with wave.open(str(wpath), 'rb') as wf:
            dur = wf.getnframes() / wf.getframerate()
            sr = wf.getframerate()
            ch = wf.getnchannels()
            print(f"  {wname}: {dur:.3f}s (SR={sr}, Ch={ch})")
            total_narr_dur += dur
print(f"Total narration duration (10 clips): {total_narr_dur:.3f}s")

print("\n=== VIDEO CLIPS INFO ===")
for i in range(1, 10):
    vpath = Path(f"assets/video/scene_{i:02d}/shot_{i:02d}.mp4")
    mpath = Path(f"assets/video/scene_{i:02d}/shot_{i:02d}.json")
    if mpath.exists():
        mdata = json.loads(mpath.read_text(encoding='utf-8'))
        vmetrics = mdata.get('video_metrics', {})
        print(f"  shot_{i:02d}: width={vmetrics.get('width')}, height={vmetrics.get('height')}, fps={vmetrics.get('fps')}, dur={vmetrics.get('duration_s')}s, size={vpath.stat().st_size} bytes")

print("\n=== SUBTITLES CONTENT ===")
srt_text = Path("outputs/radio_cut_v1.en.srt").read_text(encoding='utf-8')
print(srt_text)
