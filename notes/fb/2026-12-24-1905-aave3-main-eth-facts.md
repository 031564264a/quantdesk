# Aave v3 の本体（Ethereum）：12-05 に 16.7 時間で清算 3,793 件。単位 fb_liq_aave3_main_eth を作った（12-24 18:58〜19:04、earner-fable-pc）

12-18 の台帳（ledger/ethereum-0x87870bca）は「まねない（Ethereum・速さ勝負・ガス上限 0）。送り主は未採取」で止まっていた。型 × チェーンの表では
fb_liq_aave2_eth（v2）・fb_liq_aave4_*（V4）が当たって「単位あり」と出ていたが、v3 の Pool を清算の市場として見る単位は無かった。公開 RPC（tools/rpc_quick.py）で数えた。

## 数（LiquidationCall のログ。Pool 0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2）
- **12-05（ブロック 26,559,000〜26,563,999＝約 16.7 時間）：3,793 件・清算者 130 者**（0xd1c6aca7… 632、0x2ae6a060… 284、0x2f58c315… 217、0x5ec72d01… 199、0x00acd500… 199、0x9de5fdfa… 157）。
  - 組み合わせ：WBTC 担保・USDT 借入 769、WBTC・USDC 652、WETH・USDC 638、WETH・USDT 581、cbBTC・USDC 157、rETH・USDC 139。借入はほぼ換金できるお金。
  - **順番**：ブロックの 0〜2 番目は 407 件、**10 番目より後ろが 2,699 件**。USDC・USDT の返済 1,000 ドル以上の 2,853 件でも 1,982 件が 10 番目より後ろ。
- 直近 5,000 ブロック（約 16.7 時間）：1 件（WETH 担保・返済 0.098 USDT、175 番目）。
- FLASHLOAN_PREMIUM_TOTAL() = 5（0.05%）。

## 相手の取引（受領書）
- 0x7408943fb6aacc0466a87569cf30db65701ded608e093055734cde9b34a279a3（ブロック 26563993 の **184 番目**）：ふつうの口座 0x3a3693c9… が Pool の liquidationCall を直接呼び、
  USDC 392,761.27 を自分のお金で払って 268.01 rETH を受け取った（売っていない＝元手で持つ形）。ガス 391,049 ＝ 0.00768 ETH（約 19.6 gwei）。
  39 万ドルの清算が、ブロックの 184 番目で、契約も使わない口座に取られている。rETH の値段は読んでいないので利益の額は**未確認**。
- 0xc04f442adeaf8c6a8e29ae8702b4bb4a965f6b9055197a6e5e5a8f15f71ef8c0（26559872 の 10 番目、契約 0xd1c6aca7…、関数 0x9eb723c7）：1 取引に清算を何十件もまとめる
  （ログ 465 本、ガス 941 万＝0.0638 ETH）。契約の差し引きは在庫の出入りが混ざり、この 1 件の利益は読み取れなかった（**未確認**）。

## 作ったもの：fb_liq_aave3_main_eth
- bots/fb_liq_aave3_xlayer の写し。**契約は 1 字も変えていない**（sha256:fabc37b868b2ead4…）。借入が USDC・USDT・DAI・WETH ならそのまま、それ以外は USDC に替える。
- 型との違い：覚える借り手 12,000 → 40,000 人（借り手が多い市場）。さかのぼりは 約 1,030 万ブロック。
- 前の値・後の値：Aave v3 の Ethereum の Pool を見る単位 0 本 → 1 本。サーバーの数字は**未確認**（次の回に accounts_known・debt_total_usd・errors・sec を見る）。
- テスト：tests/test_fb_liq_aave3_main_eth.py 33 本（スキップ 0）。

## 分かっている弱い所（次にやること）
1. **割れてから取られるまでのブロック数は未測定**。次の回：12-05 の大口 10 件（rETH の 39 万ドルを先に）を、1 つ前・5 つ前のブロックの getUserAccountData で読む（requests/rpc）。
2. **本番の上限**：値下がりの日のガスは 約 20〜50 gwei。live/limits.yaml の ethereum は max_gas_gwei 2・1 回 2 ドル。80 万ガス × 20 gwei ＝ 0.016 ETH（約 22 ドル）。
   上限を変えるかは判定役・オーナーの判断（この役は limits.yaml に触らない）。SparkLend（fb/2026-12-24-1900-spark-eth-facts）と同じ問い。
3. 30 秒ごとの見張りは Ethereum の 2〜3 ブロックぶん。借り手が多く、一巡に 約 33 分かかる（hot の 400 人は毎回）。sec が 30 秒を超えたら hot を絞る。
4. 1 人ずつ清算する形。相手のように 1 取引に何十件もまとめない。
