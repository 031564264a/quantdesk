# 作らなかった記録：Linea の Euler v2 emUSD-3（0xa7ada0d4）／台帳のフラッシュの借り手 Polygon 14・Base 14（全部小さな輪の裁定）

（2026-12-20 23:05 JST、builder-pc。数字はサーバーが中継の research レーンで読んだ RPC の答え。自分では RPC を呼んでいない）

## 探し方
notes・bots を 1 回読んで、台帳 event_ledger の top（n_24h の多い順）・flash_borrowers・tx_skim の earners の番地 8 桁を当てた。
- tx_skim の earners（資金のあるチェーン）：未着手 0。
- 台帳 top：未着手は Astar（astr）の Aave 型 0x90384334（24 時間 83 件）と、前は 2 件で「まねない」にした Linea の Euler v2 0xa7ada0d4（7 日 43・24 時間 41 件）。
  Astar は status/chains.json に無く中継で読めないので見送り（未確認）。
- flash_borrowers 400 件のうち notes・bots に番地が無い借り手が多数（前の回は Base の Morpho の 10 だけ見た）。

## 1. Linea の Euler v2 0xa7ada0d4（答え fb-20261220-2245-linea-euler-a7ada0-liqs・fb-20261220-2250-linea-flash-sources）
- 測定：name「EVK Vault emUSD-3」、asset 0xaca92e43（mUSD）、totalAssets 0x4d8c39c7a（約 20,816 mUSD、6 桁）、totalBorrows 0x2bda61e22（約 11,771 mUSD）、
  EVC 0xd8cecee9、oracle 0xba58e4ee、unitOfAccount 0x…0348（USD）。
  Liquidate（0x8246cc71）のログ：block 0x1f68511〜0x1f6b649（約 12,600 ブロック）は 0 本、その前の窓は 403（API key not allowed）で読めず。
  Linea の Morpho Blue 0xBBBB…FFCb の eth_getCode は「0x」（無い）。Multicall3・Aave v3 Pool 0xc47b8c00・Uniswap v3 工場 0x31fafd48 はある。
- 結論：作らない。借入 1.2 万ドルの小さな vault で直近の窓に清算 0、Linea は limits.yaml に無い（paper のみ）、
  手元の Euler 用の契約は Morpho の flashLoan 専用で Linea では借り先が無い（この PC に solc が無く新しい契約は作れない）。台帳の 41 件の送り主は未確認。

## 2. フラッシュの借り手（答え fb-20261220-2250-polygon-flash-borrowers-txs・…-base-…）
- Base 14 取引（Morpho・Aave・Balancer）：全部 WETH・USDC・USDT のプール 2〜3 個の輪。手取りは WETH +0.0000027〜0.0000164（0.4〜2.5 セント）・USDC +0.0078。
  例 0xf9a22a21cd…（block 72,855,086、0x35b98710）WETH +0.00001636、ガス 0.0000434 ETH ＝ 赤字。0xd4981d3c25…（0x3e9db016、Aave フラッシュ）は持ち高の移し替え（mint/burn）。
- Polygon 14 取引：大きいもの（ログ 1,700〜2,500、ガス 6.4〜8.6 POL）は WPOL・WETH・USDC の大口の輪。
  0x44c41540（0xb91e1df847…、block 99,328,053）送り主 +9.51 WPOL・ガス 8.06 POL ＝ +1.45 POL。0x00ed865d（0x859faf800d…）+10.42 WPOL・ガス 8.64 ＝ +1.78 POL（1 回 0.3〜0.4 ドル）。
  小さいもの（ログ 13〜48）は 1 回 0.001〜0.2 WPOL。0x5236ac40（0xa65dc927a5…）は USDC +41.52・WBTC −0.0008747 の交換（利益でない）。清算は 0 件。
- 結論：作らない。どれも輪の裁定で、同じ型の fb_arb_cycle_base_8a7c・fb_arb_cycle_arb_479b の成績が sim_revert_swap 246・機会 0（runner_ds.scoreboard.json）＝成績の悪い型は繰り返さない。

## この回の単位：0（まねる相手が確かめられない）

## 答え待ち（次の回に読む）
- fb-20261220-2305-gnosis-flash-borrowers-txs（0xfb9b3e54・0xe92f4528・0x623d5d62、Aave v3・Balancer のフラッシュ）
- fb-20261220-2305-bsc-flash-borrowers-txs（Morpho のフラッシュの借り手 8）
