# wanko_video

わんこショート動画の編集スクリプト。

参考にしている型（上部の黒帯タイトル、右側の縦書き明朝テロップ、黒画面での話の転換、ドンと出る一言）で
1080x1920 の縦動画を書き出します。

## 使い方

1. `edits/` に JSON を作る（`edits/tsumugi_shibasui.json` を見本に）
   - `source`: 元動画（JSON からの相対パスか絶対パス）
   - `title`: 上部の黒帯に出す2行タイトル
   - `segments`: 使う区間（`start`/`end` 秒）か、黒画面カード（`card` と `dur`）
   - `captions`: 区間の中での秒数で指定。`style` は `vertical`（縦書き・既定）/ `punch`（大きく一言）/ `bottom`
2. `python3 make_short.py edits/xxx.json`

- `mosaic`: 人の顔などにモザイクをかける場合のキーフレーム JSON（`mosaic.py` 参照）

- `bgm`: `{"file": "曲.mp3", "volume": 0.3}` で BGM を薄く敷く（最後は自動でフェードアウト）

- `mute_source`: true で動画側の音を消して BGM のみにする

- `punch_zoom`: 区間の中で一瞬寄りの画にする（`{"start","end","crop":[x,y,w,h]}`）
- 効果音: テロップや黒画面カードに `"se": "ファイル名"`（`se_dir` のフォルダから）

必要なもの: ffmpeg、Pillow（raqm 対応）。フォントは `fonts/NotoSerifJP-Black.otf`（SIL OFL）。
BGM は付けず、わんこの声を音量調整して残します。BGM は YouTube ショートのアプリ内で付けるのがおすすめ。
