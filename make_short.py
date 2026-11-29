#!/usr/bin/env python3
"""わんこショート自動編集スクリプト

使い方:
    python3 make_short.py edits/xxx.json

JSON で「どの部分を使うか」「どんなテロップを出すか」を書くと、
参考ショートの型（上部の黒帯タイトル＋縦書き明朝テロップ＋黒画面の転換＋ドン！と出る一言）で
1080x1920 の縦動画を書き出す。必要なもの: ffmpeg, Pillow(raqm 対応)。
"""
import json
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_FONT = os.path.join(HERE, "fonts", "NotoSerifJP-Black.otf")


def font(size, path=None):
    return ImageFont.truetype(path or DEFAULT_FONT, size)


def draw_title(img, lines, band, fnt_path):
    """上部の黒帯と2行タイトル。"""
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, band], fill=(0, 0, 0, 255))
    size = 70
    f = font(size, fnt_path)
    # 一番長い行が横幅に収まるまで縮める
    while max(d.textlength(l, font=f) for l in lines) > W - 80 and size > 30:
        size -= 2
        f = font(size, fnt_path)
    gap = int(size * 0.35)
    total = len(lines) * size + (len(lines) - 1) * gap
    y = (band - total) // 2 + 10
    for l in lines:
        w = d.textlength(l, font=f)
        d.text(((W - w) / 2, y), l, font=f, fill="white")
        y += size + gap


def vertical_text(lines, size, fnt_path, color="white", stroke=None):
    """縦書き（右の列から左へ）のテキスト画像を作る。"""
    f = font(size, fnt_path)
    stroke = size // 7 if stroke is None else stroke
    col_w = int(size * 1.25)
    cols = []
    for l in lines:
        probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        bbox = probe.textbbox((0, 0), l, font=f, direction="ttb", features=["vert"],
                              stroke_width=stroke)
        cols.append((l, bbox))
    height = max(b[3] - b[1] for _, b in cols) + stroke * 2 + 10
    img = Image.new("RGBA", (col_w * len(cols) + stroke * 2, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, (l, bbox) in enumerate(cols):
        x = img.width - stroke - col_w * (i + 1) + (col_w - size) // 2
        d.text((x - bbox[0], stroke - bbox[1] + 5), l, font=f, fill=color, direction="ttb",
               features=["vert"], stroke_width=stroke, stroke_fill="black")
    return img


def horizontal_text(lines, size, fnt_path, color="white", stroke=None):
    f = font(size, fnt_path)
    stroke = size // 8 if stroke is None else stroke
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    widths = [probe.textlength(l, font=f) for l in lines]
    gap = int(size * 0.2)
    img = Image.new("RGBA", (int(max(widths)) + stroke * 2 + 10,
                             len(lines) * (size + gap) + stroke * 2 + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y = stroke
    for l, w in zip(lines, widths):
        d.text(((img.width - w) / 2, y), l, font=f, fill=color, stroke_width=stroke,
               stroke_fill="black")
        y += size + gap
    return img


def caption_layer(cap, band, fnt_path):
    """テロップ1つ分の 1080x1920 透過 PNG を作る。"""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    lines = cap["text"].split("\n")
    style = cap.get("style", "vertical")
    color = cap.get("color", "white")
    if style == "vertical":
        img = vertical_text(lines, cap.get("size", 92), fnt_path, color)
        x = cap.get("x", W - img.width - 40)
        y = cap.get("y", band + 60)
    elif style == "punch":  # 大きくドンと出す一言
        img = horizontal_text(lines, cap.get("size", 200), fnt_path, color)
        x = cap.get("x", (W - img.width) // 2)
        y = cap.get("y", band + 140)
    else:  # "bottom" 横書きの補足
        img = horizontal_text(lines, cap.get("size", 72), fnt_path, color)
        x = cap.get("x", (W - img.width) // 2)
        y = cap.get("y", 1250)
    layer.alpha_composite(img, (max(0, int(x)), max(0, int(y))))
    return layer


def run(cmd):
    subprocess.run(cmd, check=True)


def build(cfg_path):
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(cfg_path))
    fnt_path = cfg.get("font")
    band = cfg.get("band", 330)
    out = os.path.join(base, cfg["output"]) if not os.path.isabs(cfg["output"]) else cfg["output"]
    tmp = tempfile.mkdtemp(prefix="short_")

    source = cfg["source"] if os.path.isabs(cfg["source"]) else os.path.join(base, cfg["source"])
    if cfg.get("mosaic"):  # 人の顔などにモザイク（mosaic.py のキーフレーム JSON）
        keyfile = os.path.join(base, cfg["mosaic"])
        mosaicked = os.path.join(tmp, "source_mosaic.mp4")
        run([sys.executable, os.path.join(HERE, "mosaic.py"), source, keyfile, mosaicked])
        source = mosaicked
    cfg["source"] = source

    title = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_title(title, cfg["title"], band, fnt_path)
    title_png = os.path.join(tmp, "title.png")
    title.save(title_png)

    parts = []
    for i, seg in enumerate(cfg["segments"]):
        caps = seg.get("captions", [])
        inputs, filters = [], []
        if "card" in seg:  # 黒画面に縦書き
            dur = seg["dur"]
            inputs += ["-f", "lavfi", "-i", f"color=black:s={W}x{H}:r={FPS}:d={dur}",
                       "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={dur}"]
            caps = [{"text": seg["card"], "style": "vertical", "size": seg.get("size", 110),
                     "start": 0, "end": dur, "center": True}] + caps
            filters.append("[0:v]null[v0]")
            audio = "1:a"
        else:
            src = seg.get("src", cfg["source"])
            src = src if os.path.isabs(src) else os.path.join(base, src)
            dur = seg["end"] - seg["start"]
            inputs += ["-ss", str(seg["start"]), "-t", str(dur), "-i", src]
            zoom = seg.get("zoom", 1.0)
            filters.append(
                f"[0:v]scale={int(W*zoom)}:{int(H*zoom)}:force_original_aspect_ratio=increase,"
                f"crop={W}:{H},setsar=1,fps={FPS}[f];"
                f"color=black:s={W}x{H}:r={FPS}:d={dur}[bg];"
                f"[bg][f]overlay=0:{band}:shortest=1[v0]")
            audio = "0:a"
        n = 1 if "card" not in seg else 2
        inputs += ["-i", title_png]
        filters.append(f"[v0][{n}:v]overlay=0:0[v1]")
        n += 1
        last = "v1"
        for j, cap in enumerate(caps):
            layer = caption_layer(cap, band, fnt_path)
            if cap.get("center"):
                bbox = layer.getbbox()
                img = layer.crop(bbox)
                layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                layer.alpha_composite(img, ((W - img.width) // 2,
                                            band + (H - band - img.height) // 2))
            p = os.path.join(tmp, f"cap_{i}_{j}.png")
            layer.save(p)
            inputs += ["-i", p]
            s, e = cap.get("start", 0), cap.get("end", dur)
            filters.append(f"[{last}][{n}:v]overlay=0:0:enable='between(t,{s},{e})'[c{j}]")
            last = f"c{j}"
            n += 1
        part = os.path.join(tmp, f"part_{i:02d}.mp4")
        run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(filters),
             "-map", f"[{last}]", "-map", audio, "-t", str(dur),
             "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-ar", "48000", "-ac", "2", part])
        parts.append(part)

    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as fh:
        fh.writelines(f"file '{p}'\n" for p in parts)
    af = cfg.get("audio_filter", "loudnorm=I=-16:TP=-1.5:LRA=11")
    bgm = cfg.get("bgm")
    if not bgm:
        run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
             "-c:v", "copy", "-af", af, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    else:  # わんこの声の下に BGM を薄く敷き、最後はフェードアウト
        bfile = bgm["file"] if os.path.isabs(bgm["file"]) else os.path.join(base, bgm["file"])
        total = sum(s.get("dur", s.get("end", 0) - s.get("start", 0)) for s in cfg["segments"])
        fade = bgm.get("fade_out", 1.5)
        music = (f"[1:a]atrim=start={bgm.get('start', 0)},asetpts=PTS-STARTPTS,"
                 f"atrim=end={total},")
        if cfg.get("mute_source"):  # 動画側の音を消して BGM のみ
            fc = (music + f"loudnorm=I=-16:TP=-1.5:LRA=11,"
                  f"afade=t=out:st={max(0, total - fade)}:d={fade}[a]")
        else:
            fc = (f"[0:a]{af}[voice];" + music +
                  f"volume={bgm.get('volume', 0.3)},afade=t=out:st={max(0, total - fade)}:d={fade}[music];"
                  f"[voice][music]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89[a]")
        run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-i", bfile,
             "-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    print("書き出し完了:", out)


if __name__ == "__main__":
    build(sys.argv[1])
