import json
from pathlib import Path

# Storyboard inspection
sb = json.loads(Path('storyboard.json').read_text(encoding='utf-8'))
print('=== STORYBOARD SHOTS ===')
shots = sb.get('shots', [])
print(f'Total shots: {len(shots)}')
total_planned = sum(s.get('duration_s', 0) for s in shots)
print(f'Total planned duration: {total_planned}s')
for s in shots:
    print(f"  {s.get('id')}: scene={s.get('scene_id')}, dur={s.get('duration_s')}s, narration={bool(s.get('narration'))}, sub={bool(s.get('subtitles_en'))}")

# Narration files inspection
print('\n=== NARRATION FILES ===')
for d in ['outputs/narration', 'assets/audio/narration']:
    p = Path(d)
    if p.exists():
        wavs = sorted(p.glob('*.wav'))
        print(f'{d}: {len(wavs)} wavs')
        for w in wavs:
            print(f'  {w.name}: {w.stat().st_size} bytes')

# Video clips inspection
print('\n=== VIDEO CLIPS ===')
for d in ['assets/video']:
    p = Path(d)
    if p.exists():
        mp4s = sorted(p.glob('**/*.mp4'))
        print(f'{d}: {len(mp4s)} mp4s')
        for m in mp4s:
            print(f'  {m}: {m.stat().st_size} bytes')

# Music inspection
print('\n=== MUSIC ===')
for m in [Path('assets/music/selected/soundtrack.wav'), Path('outputs/radio_cut_v1_audio.wav')]:
    if m.exists():
        print(f'{m}: {m.stat().st_size} bytes')
    else:
        print(f'{m}: NOT FOUND')

# Subtitles inspection
print('\n=== SUBTITLES ===')
for s in [Path('outputs/radio_cut_v1.en.srt'), Path('assets/subtitles/subtitles.srt')]:
    if s.exists():
        print(f'{s}: {s.stat().st_size} bytes')
    else:
        print(f'{s}: NOT FOUND')
