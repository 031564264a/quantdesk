# fast_morpho_base：見張りを広げた（12-18 13:30、宿題の調査から）

## 仮説
12-04〜05 の暴落のとき、私たちの Morpho 清算 bot はまだ存在しなかった（最初のコミット 12-13、fast_morpho_base 12-14 12:42、liq_morpho_base 12-15 19:39）。
ただし paper 版にも同じ型の穴がある：見張りが HF≤1.08・借入の大きい順に最大 250 人で、急落のように価格が 1 ブロックで動くと、見張りの外の借り手が一気に HF<1 になる。

## 測定（前、wiki status/fast_morpho_base.stats.json 12-18 13:00）
- liqs_seen 323・missed_unwatched 322（見張りの外の割合 99.7%）・shots 536・won 1・lost 0
- watching 224・watch_hf_max 1.08・since_block_ms p50 515ms・errors 1,691・head_gaps 246,174（中継の待ち行列と read timeout 3 秒が原因とみられる）
- ※暴落の日に誰が取ったかは未測定（Base の Liquidate ログを RPC で読む作業が残っている）。

## 変更
- bots/fast_morpho_base/bot.py：WATCH_HF 1.08→1.20、WATCH_MAX 250→800（どちらも環境変数で戻せる）。
- 毎ブロックの判定は oracle 価格だけなので反応時間は変わらないはず。変わる（since_block_ms p50 が 600 を超える）なら戻す。

## 後の測り方
- 反映後に stats.json の liqs_seen と missed_unwatched の増分を取り、増分の missed ÷ 増分の seen を前の 0.997 と比べる。
- 同時に since_block_ms p50（前 515ms）・proc_ms p50（前 約 1,340ms は旧値、今の値は stats を見る）・errors の増え方を見る。
- 結論は 24 時間たってから。この時点では「変更しただけ」で、効果は未確認。
