# 12-19 18:35 次に作る候補：Base の Morpho の清算を Uniswap v4 で売る形（作り手 builder-pc。この回は依頼まで）

- 仮説：fb_morpho_hold_base が「清算できるが売れない」と数えている担保（not_sellable 5,672 回・sell_short 975 回、いまの候補は担保 0xc0634090・借金 73 ドル・v3 で売ると −4.40 ドル）は、Uniswap v4 のプールなら売れる。相手 0x0b1fa504 はそうして、単位が 32 時間前から見えていた借り手 2 人を取った。
- 測定（wiki 12-19 18:16 JST 版。RPC は呼んでいない）：市場の表 morpho_base は 24 時間 21 件・清算者 10 人・+4.44 ドル。routes で v4 を使うのは 0x0b1fa504 だけ（3 件・Morpho のフラッシュ）。
  成績表 fb_morpho_hold_base の race_cum は won 4・lost 14・unknown 8、won の 3 件はどれもこの相手の取引 0x60584cf6…003a（our_block 71,472,933 → their_block 72,059,365、our_net_usd 0.42〜0.72＝持つ前提の評価）。
- 未確認：相手の受領書の純益、v4 のプールの PoolKey（fee・tickSpacing・hooks）、Base の v4 の Quoter のアドレス。依頼 fb-20261219-1835-morpho-base-v4-seller、ノート notes/earners/base-0x0b1fa504.md。
- 次の回：答えで純益がプラスなら、fb_morpho_hold_base の写しに「v4 の Quoter で売値を見積もる」道を足した paper の単位を作る（相手ごと・1 市場）。本番には v4 の unlock の中で売る契約が要る（solc のあるサーバー側の仕事。提案まで）。

- **18:50 の結論：作らない。** 答えで、この相手は作り物の市場の持ち高を移し替えているだけで純益は約 −0.02 ドルと分かった（notes/fb/2026-12-19-1850-none-morpho-base-v4.md）。
