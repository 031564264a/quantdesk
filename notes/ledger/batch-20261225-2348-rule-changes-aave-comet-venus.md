# 清算の基準・値段の係が替わった回を、Aave 型 79・Comet 28・Venus の小さい池 で全部見た（2026-12-25 23:12〜23:46 JST、scout-pc）

仮説：運営の変更が効く瞬間に口座が割れる口は、Moonwell のほかにもある。過去の状態を 25〜51 点で読めば、ログを読めない長い期間でも出る。

## 結果 1：Compound v3 の市場の畳み（当たり）
Scroll 2026-11-25・Mantle 2026-11-27。1 取引で 約 +1,024 ドル・約 +566 ドル。→ notes/earners/2026-12-25-comet-winddown-execute-and-absorb.md

## 結果 2：Aave v2・v3 型 79 個の清算の基準（60 日・25 点、道具 tools/scout_batch_ltdrops.py）
下がった回は 6 回だけ。直後 1 時間の清算は、読めた 5 回で 0 件。
| チェーン | ブロック | 下げ | 1 時間の清算 |
|---|---|---|---|
| arbitrum 0x794a6135 | 531,999,457 | wstETH 79→78.5% | 0 |
| avalanche 0x794a6135 | 102,744,679 | BTC.b 75→74.5% | 0 |
| ethereum 0x87870bca | 26,600,048 | rETH 79→78.5%・LBTC 75→74.5% | 0 |
| pls 0xc14b5de7 | 28,021,486・28,031,134 | HEX 57→56%・WPLS 57→56% | 0・0 |
| okb 0xe3f3caef | 75,312,641 | eMode 9 の 94.41→94.37% | 読めない |
- 5 個は読めず（hdx 2・zkcro・arc・igra）、点が少ないもの：astr 10・11／25、fuse 1、sei 18、robinhood 2 個とも 1（新しい）＝**未確認**。

## 結果 3：同じ 79 個の値段の係の入れ替え（チェーンの今の速さで 120 日分・31 点、道具 tools/scout_batch_sourceswap.py）
段差が大きいのに、清算はほとんど起きていない。
| いつ（UTC） | チェーン | 段差 | 清算 |
|---|---|---|---|
| 2026-12-23 17:28〜20:38 | metis・soneium・scroll・zksync（Aave v3 の閉じる市場） | WETH −9.2〜−10.0%、METIS −10.4%、ZK −11.4%（固定の値段になった） | metis：同じ取引で 1 件（ほかに 7,491 ブロック後の塵）、soneium：同じ取引で 1 件・81 ブロック後に塵（22 区間中 6 が読めない）、zksync 7 件（53〜541 ブロック後、返済は 1 件 0.40〜0.71 ドル）、scroll 0 |
| 2026-10-12 | ethereum・arbitrum・avalanche・optimism・polygon・celo | MAI −4.3%、sUSD −24.6%（optimism）、ZRX −21.4%・ENJ +47%（Aave v2）など、古い小さいコイン | 0〜1 件 |
- **metis・soneium の同じ取引の人**：契約 0x47b6f4f9125d4fc0e9bb6bebe4357a86ae1c3ab9（送り主 0x75f1dfa24f545fd01ced9a2e84cf5a45bc0da56b）。Aave の変更の実行と清算を 1 取引に入れた。
  metis 0xac9463ecf81aaa1109b8e127f4874529893fb49a81efeb6e15998e10287e2e0d：167.83 USDT を返して 175.38 USDC（送り主の +7.29 USDC は前のノートの値）。soneium 0x076725654ea16a7a49bb106b563fac95ffc408303392b693199fd5f8db7d32cb：18.53 USDC.e を返して 19.37、送り主に +0.83 USDC.e。
  ＝型は同じだが額が小さい。この番地は前からノートにある（earners/metis-0x75f1dfa2・soneium-0x47b6f4f9）が、「実行 ＋ 清算」とは書いていなかった。
- いまの固定の値段（23:43 に読んだ）：zksync WETH 1,369.67・scroll 1,363.03・soneium 1,368.80・metis 1,367.01。固定の直前のオラクルは 1,513 前後。借金は zksync 約 5.7 万・scroll 約 17.1 万・soneium 約 1.1 万・metis 約 2.0 万ドル、年利 20% 前後。
  担保の値段が動かないので、割れる時刻は利息から計算できる。WETH の担保は上乗せ 6〜7.5% に、市場との差が足される。fb_liq_aave3_multi がこの 4 つを見ている（前からの見立ては fb/2026-12-25-0255-aave3-metis-fixed-price）。**scroll がいちばん大きい**。借り手ごとの割れる日は読んでいない＝未確認。
- base 0x8f44fd75 は 13 回分の変更が出たが、昔（2024-12〜2025-06 ごろ）の入れ始めのもの。Base はブロックが今 約 0.2 秒で、「120 日分」が古い時期まで届くため。

## 結果 4：Venus の小さい池（Isolated Pools）の清算の基準（60 日・51 点、markets() の 3 つ目の語）
前の回は 2 つ目の語（借りられる率）を見ていた。清算の基準は 3 つ目なので読み直した。
| チェーン・池 | 市場 | 読めた点 | 下がった回 |
|---|---|---|---|
| **zksync コア 0xdde4d098** | 9 | 51/51 | **1**（2026-07-14、4 市場が 0 へ → 361 件の清算。earners/2026-12-25-venus-zksync-threshold-to-zero） |
| ethereum コア 0x687a01ec・Curve 0x67aa3ecc・ETH の仲間 0xf522cd03・Ethena 0x562d2b6f | 23・2・9・4 | 41・42・24・36 | 0 |
| arbitrum コア 0x317c1a57・ETH の仲間 0x52bab1af | 7・3 | 30・35 | 0 |
| bsc の 8 つ（0x94c1495c・0x3344417c・0x1b43ea86・0xd933909a・0x23b4404e・0x33b6fa34・0xbe609449・0x9df11376） | 2〜8 | 29〜44 | 0 |
| optimism 0x5593ff68・unichain 0xe22af1e6・base 0x0c7973f9 | 5・7・5 | 51・51・51 | 0 |
- zksync は 5,200,000 ブロック（2026-07 からの平均が 1 ブロック 約 6 秒なので 60 日よりずっと長く、2026-07-14 まで届いた）。base は 260 万ブロック＝今の間隔（約 0.2 秒）では 約 6 日分しか無い。opbnb は読めず。
- 前の回（batch-20261225-2257-timelock-map）の「zksync Venus：下がった回 0」は、見る語を誤った結果だった（借りられる率だけが先に下がっていて、清算の基準は別の語）。
- 道具の直し：scout_batch_cfdrops.py は、Venus の小さい池の LiquidateBorrow（番地が topics に入る）で落ちていた。両方の形を読む（テスト 1 本）。

## 学び
- 「実行の瞬間に割れる」口は、小さい引き下げ（0.5〜1%）では 0 件、**市場を畳む時（基準を 0 近くへ）に全員が割れて大きい**。見るのは「畳み」の予約。
