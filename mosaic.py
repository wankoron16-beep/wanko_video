#!/usr/bin/env python3
"""人の顔などにモザイクをかけた素材を作る。

使い方: python3 mosaic.py 元動画 キーフレーム.json 出力.mp4

キーフレーム JSON: {"style": "mosaic"|"blur", "block": 40, "keys": [[秒, x1, y1, x2, y2], ...]}
座標は元動画のピクセル。キーの間は直線で補間し、最初より前・最後より後は端の値を使う。
null を入れた行 ([秒, null]) からはモザイクなし（次のキーまで）。
"""
import json, subprocess, sys
import cv2, numpy as np

src, keyfile, out = sys.argv[1:4]
cfg = json.load(open(keyfile, encoding="utf-8"))
keys = sorted(cfg["keys"], key=lambda k: k[0])
block = cfg.get("block", 40)
style = cfg.get("style", "mosaic")  # "mosaic" または "blur"
strength = cfg.get("blur", 60)       # ぼかしの強さ（ピクセル）
feather = cfg.get("feather", 30)     # 境目をなじませる幅

def box_at(t):
    if t <= keys[0][0]:
        return keys[0][1:] if keys[0][1] is not None else None
    for a, b in zip(keys, keys[1:]):
        if a[0] <= t <= b[0]:
            if a[1] is None:
                return None
            if b[1] is None:
                return a[1:]
            r = (t - a[0]) / (b[0] - a[0])
            return [a[i] + (b[i] - a[i]) * r for i in range(1, 5)]
    return keys[-1][1:] if keys[-1][1] is not None else None

cap = cv2.VideoCapture(src)
fps = cap.get(cv2.CAP_PROP_FPS)
w, h = int(cap.get(3)), int(cap.get(4))
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                        "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-i", src,
                        "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-crf", "14",
                        "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "copy", out],
                       stdin=subprocess.PIPE)
i = 0
while True:
    ok, f = cap.read()
    if not ok:
        break
    b = box_at(i / fps)
    if b:
        x1, y1, x2, y2 = [int(round(v)) for v in b]
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(w, x2), min(h, y2)
        if x2 > x1 and y2 > y1:
            if style == "blur":  # すりガラス風の強いぼかし。境目もふんわりさせる
                pad = feather
                X1, Y1 = max(0, x1 - pad), max(0, y1 - pad)
                X2, Y2 = min(w, x2 + pad), min(h, y2 + pad)
                roi = f[Y1:Y2, X1:X2]
                small = cv2.resize(roi, None, fx=0.125, fy=0.125, interpolation=cv2.INTER_AREA)
                small = cv2.GaussianBlur(small, (0, 0), strength / 8)
                blurred = cv2.resize(small, (X2 - X1, Y2 - Y1), interpolation=cv2.INTER_LINEAR)
                mask = np.zeros((Y2 - Y1, X2 - X1), np.float32)
                mask[y1 - Y1:y2 - Y1, x1 - X1:x2 - X1] = 1.0
                if pad:
                    mask = cv2.GaussianBlur(mask, (0, 0), pad / 2)
                    mask[y1 - Y1:y2 - Y1, x1 - X1:x2 - X1] = 1.0  # 中は必ず完全にぼかす
                m = mask[..., None]
                f[Y1:Y2, X1:X2] = (blurred * m + roi * (1 - m)).astype(np.uint8)
            else:
                roi = f[y1:y2, x1:x2]
                small = cv2.resize(roi, (max(1, (x2 - x1) // block), max(1, (y2 - y1) // block)),
                                   interpolation=cv2.INTER_AREA)
                f[y1:y2, x1:x2] = cv2.resize(small, (x2 - x1, y2 - y1), interpolation=cv2.INTER_NEAREST)
    enc.stdin.write(f.tobytes())
    i += 1
enc.stdin.close()
enc.wait()
print("モザイク完了:", out, i, "frames")
