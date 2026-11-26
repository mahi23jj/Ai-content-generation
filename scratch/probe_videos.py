import subprocess
import json
import shutil
import os
from pathlib import Path

def get_bin(name):
    w = shutil.which(name)
    if w:
        return w
    local_app = os.environ.get('LOCALAPPDATA', '')
    gyan = Path(local_app) / 'Microsoft' / 'WinGet' / 'Packages' / 'Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe' / 'ffmpeg-9.1-full_build' / 'bin' / f'{name}.exe'
    if gyan.exists():
        return str(gyan)
    return name

ffprobe = get_bin('ffprobe')
print(f"Using ffprobe: {ffprobe}")

print("=== PROBING ASSETS/VIDEO ===")
total_dur = 0.0
for i in range(1, 10):
    p = Path(f'assets/video/scene_{i:02d}/shot_{i:02d}.mp4')
    cmd = [
        ffprobe, '-v', 'error',
        '-show_entries', 'format=duration:stream=width,height,r_frame_rate,nb_frames,codec_name',
        '-of', 'json', str(p)
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    data = json.loads(res.stdout)
    fmt = data.get('format', {})
    stream = data.get('streams', [{}])[0]
    w = stream.get('width')
    h = stream.get('height')
    fps = stream.get('r_frame_rate')
    nb = stream.get('nb_frames')
    dur = float(fmt.get('duration', 0.0))
    codec = stream.get('codec_name')
    total_dur += dur
    print(f"shot_{i:02d}: {w}x{h}, {fps} fps ({codec}), frames={nb}, duration={dur:.2f}s, size={p.stat().st_size} bytes")

print(f"Total raw video duration: {total_dur:.2f}s")
