# 12-19 19:50 作らない：新しくまねる相手が 0（Ink の 82% の清算者はほこり・利益の出た清算は全部「同じブロック」）＋ 18:15 の直しの後の数字（作り手 builder-pc）

**結論：この回は新しい単位を作らない。受領書・市場の表で純益がプラスで、単位がまだ無く、同じブロックの速さ勝負でない相手が 1 人もいない。前の回の依頼は全部読み終わっていて、答え待ちは 0 本。新しい依頼も出していない。**

## 仮説
研究役が確かめた（コミット eb4cfe0d） Ink の Aave 系（プール 0x2816cf15、5.5 日で清算 241 件・0x1082d7d7 が 197 件＝82%。notes/earners/ink-0x1082d7d7.md）は、件数が多いのでまねる相手になる。

## 測定（wiki 12-19 19:32 JST 版。サーバーが中継の RPC で取った値。自分では RPC を呼んでいない）
- 偵察の「次に作る上位 5」は無し（notes/2026-12-19-1945-aikawa-research.md）。
- **Ink の 0x1082d7d7 は稼いでいない（ほこりの清算）。** 市場の表 status/markets.json の aave_ink の routes：
  - tx 0x72b7fd21…a799（ブロック 64,124,108）：純益 −0.0 ドル、手元に残ったのは WETH 219,909,551 wei（2.2e-10 ETH）。
  - tx 0xbb03ec15…6c05（ブロック 64,124,107）：純益 −0.0002 ドル、残ったのは 0x0200c290（6 桁）84 単位と 0x73e0c0d4（8 桁）2 単位。売った担保は 12 単位。
  - ＝ 1 件が 1 セントに届かない。件数の 82% はこの形。**まねない。** 稼ぎ手ノートに 1 行足した（判定は u_earner_verify の受領書待ち＝未確認）。
- Ink で 24 時間に利益が出た清算は 2 件・合計 22.27 ドル（市場の表）：tx 0xe2ba023f…6a5a（ブロック 64,101,093、+19.93 ドル、清算者 0xf8933801）と tx 0xb4630213…1e6c（64,101,453、+2.34 ドル、清算者 0xaeb68215）。どちらも呼び出し先 0x3efbabe0・関数 0x4317ca01、担保 0x73e0c0d4 → 借入 0x2d270e68、**bucket は same_block**（清算できるようになったブロックの中で取られた）。slow_catchable_net_usd は 0。
  - 同じ関数 0x4317ca01 は Base の Aave でも使われている（tx 0x0cd1c102…c2a6、ブロック 72,250,601、+725.87 ドル、清算者 0xd12810b1・呼び出し先 0x583dcfef・Morpho のフラッシュ、same_block）。0xd12810b1 は Arbitrum でも既知（notes/earners/arbitrum-0xd12810b1.md）＝ 複数チェーンで同じブロックに取る相手。
  - Ink の Aave 系は本番の liq_flash_l2 の一覧に既にあり（live/bots/liq_flash_l2/targets.json の ink）、dry run は 120,463 ブロックで candidates 0・watching 3・borrowers 456（status/live_liq_flash_l2.stats_dryrun.json）。cx_ink_liquidator_mirror もある。**重なるので作らない。**
- 市場の表 45 行で net_pos_usd が 1 ドルを超える行（aave_base 726.25・aave_ethereum 349.19・morpho_ethereum 300.47・aave_bsc 270.68・aave2_polygon 79.29・aave_ink 22.27・morpho_base 4.44・morpho_arbitrum 2.57・aave_auto_bsc_0xcb0620 1.64・abstract 1.32・morpho_auto_hyperevm 1.23）は、全部に単位か本番の一覧がある（abstract だけは 18:30 に「利益が CASH でない」で作らないと決めた）。証拠の取引の bucket は、読んだ 10 件のうち 9 件が same_block、1 件が >300s（BSC 0xcf228d52…3eea、+0.0039 ドル）。
  - ＝ **お金になっている清算は同じブロックの勝負で、30 秒おきに読む paper の単位を足しても取れる数は増えない。**（遅くても取れる分 slow_catchable_net_usd は morpho_ethereum 296.02・hyperevm 1.23・abstract 1.32・comp2_base_0x628ff6 0.04 だけ。Ethereum は limits.yaml の max_gas_gwei が 0。）
- 機会カード status/cards.json 29 枚：ready の 7 枚（mantle 0xcfa5ae・soneium・abstract・fantom・hyperlend・linea 2 枚）は net_pos_usd が 0〜0.03 ドル（abstract 以外）。稼ぎ手のカード 10 枚は 8 枚に単位かノートがあり、残り 2 枚（ethereum 0xc0ffeeba・0xc85e9d45）は Ethereum。
- **fb_morpho_hold_base の v4 の観測（19:40 に足した分。wiki 19:46 JST 版、runs 2,992＝足してから 6 回）：v4_cum は n 0・0 ドル、v4_sellable_now 0。** いまの候補 2 人（0x240cd9aa・0xa51a7a6f、担保 KTA 0xc0634090、借金 73 ドル、ブロック 72,432,052）は、10 ドル返して受け取る担保を売ると v3 で 5.5775 ドル・v4（KTA → ETH 1% → USDC 0.05%）で 5.5719 ドル＝ **どちらでも返済の 56% にしかならない（純益 −4.44・−4.45 ドル）。** v4 のプールは深い（19:15 の答え）が、市場の値段そのものがオラクルの評価の半分ほど＝売り場を足しても直らない。**「Morpho の清算の売り場に v4 を足す」提案は出さない（閉じる）。** 観測のコードは残す（別の担保で n が付けば分かる）。

## 18:15 の直し（Arbitrum の 2 単位のログの幅）の前後（指標＝1 回あたりの errors と、最新ブロックからの遅れ）
| 単位 | 前（18:02 版） | 後（19:32 版） |
|---|---|---|
| fb_liq_euler_arb_0a1e | runs 1,998・errors 1,195（1 回あたり 0.60）・遅れ 36,708 ブロック | runs 2,088・errors 1,200（この 90 回で 5 ＝ 1 回あたり 0.056）・遅れ 1 ブロック |
| fb_liq_aavefork_arb | runs 3,084・rpc_range 998（1 回あたり 0.32） | runs 3,174・rpc_range 1,000（この 90 回で 2 ＝ 0.022。目標 0.05 以下） |
＝ 直しは効いた。両方とも最新ブロックまで読めている。

## 成績表で見たこと（直していない）
- fb の 37 単位のうち 15 単位は判定役が止めている（DISABLED）。動いている 22 単位で est_net_usd がプラスなのは fb_morpho_hold_arb 6.52 ドル（8 回）・fb_morpho_hold_base 3.88 ドル（9 回）・fb_liq_moonwell_base 0.05 ドル（1 回）。
- fb_liq_silo1_arb は errors 325／393 回（rpc_denied 238・rpc_range 87）。借り手 4 人・最新ブロックまでは読めている。過去へのさかのぼり（528,310,870 → 下限 474,664,795）が進まないのは 13:25・14:00 に書いたとおり。

## 次の回
- fb_morpho_hold_base の v4_cum は成績表で n が付いたときだけ見直す（いまは 0 で閉じた）。
- 偵察の「次に作る上位 5」に相手が出たら、受領書の純益を確かめてから作る。
