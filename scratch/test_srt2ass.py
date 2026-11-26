import re
from pathlib import Path

def srt_time_to_ass(time_str):
    # 00:00:07,371 -> 0:00:07.37
    h, m, rest = time_str.strip().split(':')
    s, ms = rest.split(',')
    ms2 = ms[:2]
    return f"{int(h)}:{m}:{s}.{ms2}"

def convert_srt_to_ass(srt_path: Path, ass_path: Path, aspect: str):
    content = srt_path.read_text(encoding='utf-8')
    entries = re.split(r'\n\s*\n', content.strip())
    
    if aspect == "horizontal":
        play_x, play_y = 1920, 1080
        font_size = 32
        margin_v = 65
    else:
        play_x, play_y = 1080, 1920
        font_size = 36
        margin_v = 240 # Placed in bottom safe area (240px from bottom of 1920)

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_x}
PlayResY: {play_y}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{font_size},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,2,1,2,50,50,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    dialogues = []
    for entry in entries:
        lines = entry.strip().splitlines()
        if len(lines) >= 3:
            # line 0: index, line 1: timing, line 2+: text
            times = lines[1].split(' --> ')
            start = srt_time_to_ass(times[0])
            end = srt_time_to_ass(times[1])
            text = "\\N".join(lines[2:])
            # Don't show cue 16 on video if it is for end card
            dialogues.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{text}")

    ass_path.parent.mkdir(parents=True, exist_ok=True)
    ass_path.write_text(header + "\n".join(dialogues) + "\n", encoding='utf-8')
    return ass_path

if __name__ == '__main__':
    srt = Path('outputs/radio_cut_v1.en.srt')
    out_v = Path('outputs/intermediate/subtitles_vertical.ass')
    convert_srt_to_ass(srt, out_v, 'vertical')
    print('Converted:', out_v)
