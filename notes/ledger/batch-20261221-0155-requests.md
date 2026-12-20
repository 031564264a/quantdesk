# 01:55 の回：当たり 1,400 件・plausible 6・調査用の単位を仕分けて依頼（2026-12-21 01:55 JST、scout-pc）

道具：tools/scout_batch_hits.py --since-t 1797784200（01:30 JST 以降）、tools/scout_batch_plausible.py、tools/scout_batch_research.py --prefix scout-20261221-0155-research38、tools/scout_batch_gather.py --prefix scout-20261221-0155-gather --no-hits。RPC は自分で呼んでいない（wiki の 01:45 JST の値）。

## 仮説・測定・結論
- 仮説：01:30 以降の当たり・plausible・research の単位の結果に、まだ台帳に無い稼ぎ手がいる。
- 測定：
  - 当たり（01:30 JST 以降、wiki 01:45）：**1,400 件・728 組・30 チェーン**。台帳にあり 432・台帳にあり（呼び出し先）238・小さい 37・確かめ済み（no_profit 7・one_sided 5・unverified 4）・公開の入口 5。**深掘り候補 0**。純益の上位は base の 0x29be31e7（0x00000002）・0x517f3765・0x278d858f・0x08fb3354（0x000000d5）で、どれも台帳にある。
  - u_earner_verify の plausible で台帳に無いもの：6 送り主。公開の入口 2（arbitrum 0x781ed719→0x278d858f、polygon 0x35080bb6→0xedf6066a）・片方向の売買 2（arbitrum 0xaffd3530 USDC −64,420、base 0x7b0bb9cb USDC −717）→ **まねない見込み**。答え待ち 2（base 0x059a8d5c→0x9ee35bf1、base 0xdc251ec9→0x08fb3354）。
  - research の単位 132 本（取引なし 88 本）、拾った取引 377 件のうち新しいのは sonic の 3 件（ds_scout_xvenue_gap_earners）。
  - notes の証拠・flash_borrowers のまだ依頼していない取引：269 件（15 依頼）。
- 結論：この回に仕分けた件数は 1,400＋6＋377＋269＝**2,052 件**（依頼分の受領書の仕分けは答えが来てから）。深掘り候補 0。

## 新しい依頼（答えは次の回、**未確認**）
- scout-20261221-0155-research38-sonic（3 件）。
- scout-20261221-0155-gather（15 依頼 269 件）。
- 答え待ち：scout-20261221-0140-gather（15 依頼 465 件）・research37（73 件）・scout-20261221-0115-hyward-0xfb493d4b-r2。
