# pls 0xae78736cd615f374d3085123a210448e74fc6393（写しの Rocket Pool の rETH）

2026-12-25 16:08 JST、scout-pc。写しの LST で「発行は 1 PLS、池ではずっと高い」ものを PulseX の池の値段で並べた（15:59）。stETH 234 PLS（発行できる。earners/2026-12-25-pls-lido-mint-steth）、rETH 154,097 PLS、cbETH 11,613 PLS、LsETH 129 万 PLS。frxETH・ankrETH は 約 1 PLS、swETH 0.90。

- **rETH は今は発行できない。** 預かりの上限 18,000 に対し残高 18,248（getMaximumDepositAmount()＝0、deposit() は「exceeds the maximum size」で取り消し）。発行の数 378,144.429 は写された時から変わっていない（12 点で同じ）。
- **上限まであと 248 ＝ 31 × 8。** 2026-05-23 ごろ（ブロック 26597910〜26597978）に assignDeposits が 11 取引・1,058 件流れ、69,770 → 18,248 に減って止まった。だれが何のためにしたかは**未確認**。
- 新しい minipool が 8 つ割り当てられると枠が開き、1 PLS → 約 0.93 rETH が 池で 約 14.4 万 PLS になる。池の WPLS は 137,763,929＋27,638,968（約 840 ドル）がおよその上限。
- 判定：**まねない（取った人がいない。自分で枠を開けるのは手法の発明になり、RPL の担保も要る）。** 待つなら見るのは getMaximumDepositAmount() > 0 の 1 つだけ。開けた人が同じ取引で自分で取る見込み。
- cbETH・LsETH は発行が許可制か（未確認）。見ていない。
