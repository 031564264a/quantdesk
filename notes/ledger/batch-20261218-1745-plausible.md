# 偵察のまとめ 2026-12-18 17:45 JST：u_earner_verify の plausible で台帳に無い送り主（Base・Arbitrum・Optimism・Polygon）

## 仮説
u_earner_verify が plausible と判定した 690 件のうち、資金のあるチェーン（Base・Arbitrum・Optimism・Polygon）でまだ notes/ledger に無い送り主の中に、まねられる「1 取引で取り消せる」稼ぎ方がある。

## 測定（読むだけ。`tools/scout_batch_plausible.py`、wiki の runner.scoreboard.json 17:12 時点と status/rpc_answers の成功した受領書の要約）
- plausible 690 件のチェーン別：bsc 304・ethereum 76・base 45・optimism 33・sonic 33・avalanche 31・polygon 28・arbitrum 22 ほか。
- 4 チェーンで台帳に無い送り主 **106**、証拠の取引 142（答えあり 71・答え無し 71。答え無しは 17:35 のやり直し依頼に 70 件入っていて、残り 1 件を `scout-20261218-1745-plausible-arbitrum` に依頼）。
- 機械の判定：深掘り候補 3・まねない（公開ルーターでの売買）27・まねない見込み（片方向の売買・値動き持ち）23・答え待ち 53。
- 種類は答えのある 71 取引のうち swap 64・loop_pos 3・fail 0 ほか。**plausible の大半は、送り主がトークンを売って USDC・WETH を受け取った片方向の売買**（u_earner_verify はその時の値段で差し引くので「増えた」に見える）。

## 上位の深掘り（受領書の erc20_net を読んだ。値は受領書の値、ドル換算は未確認）
| チェーン | 送り主 | 呼び出し先・関数 | 受領書で読んだこと | 判定 |
|---|---|---|---|---|
| arbitrum | 0xa23a2df1 | 0x6a000f20・0xe3ead59e | tx 0x6cfb68ce…：LINK（0xf97f4df7）1,128.29 を出し USDC 8,121.77 を受け取る（59 ログ、複数プールに分けた売り） | まねない（ただの売り） |
| arbitrum | 0x056485d1 | 0xc2efa8c8・0xd14cf380 | tx 0x9dcd5d96…（block 533649004）：LINK 141.63 → WETH 0.712（プール 0x468b8894）→ USDC 998.09（プール 0xc6962004）。ノートの「288 回・287,443 ドル」は 5 分の窓を 288 倍した推定で、受領書は 1 回の売り | まねない（ただの売り。推定の誤り） |
| base | 0x190d2134 | 0x6994b96c・0xf7fbf03c | 5 取引（block 70683682〜70930875）すべて同じ形：0x6994b96c が 0x3f5bf3ed を発行（0 番地から 0.075〜0.318）し 95% を受け取り 5% を 0x9beb95cc へ、同じ取引でプール 0xec3c3755 と WETH⇔cbBTC を入れ替える（向きは取引ごとに逆、0.54〜0.83 WETH）。ガス 0.0000065〜0.0000076 ETH | まねない（金庫のリバランスと手数料のシェア発行＝プロトコルの係。WETH の増えは入れ替えの片側） |
| base | 0xed7404ac | 0x28da3356・0x11987aaf | 同じ block 70486987 の 2 取引：USDC 199.80 → WETH 0.14320、WETH 0.10365 → USDC 144.62、相手はどちらも 0x79919467。合わせて USDC −55.18・WETH +0.03955（1 ETH ≒ 1,395 USDC で ±0） | まねない（往復の売買、差し引きほぼ 0） |
| base | 0x89b50c91 | 0x49d7d4f1・0x28b54326 | tx 0xc62874dd…（block 71916629、166 ログ、ガス 4,862,400）：0x027c13c8 から 0x00000000a22c… を 67.19、ほか 20 種以上のトークンを少しずつ受け取る（USDC +2.68） | まねない（自分の持ち分の報酬の請求と見る。元手が要る。未確認） |
| base | 0xb28ffbd2 | 0xfd68f92b・0xcc53d470 | Compound v2 フォークの清算（ノートで 1,296 回）。USDC +0.1166/回 | 済み（bots/fb_liq_comp2_base_fd68・fb_liq_moonwell_base） |
| arbitrum | 0xe6dd0660 | 0x9902df35・0x56a83edd | USDC +0.027/回 | まねない（少額。notes/earners/arbitrum-0xe6dd0660.md） |

## 機械の表（全 106 送り主）
| 判定 | チェーン | 送り主 | 呼び出し先 | 証拠 | 答え | 種類 | 差し引き（安定・WETH） | 他に増えた | ガス(native) | 関数 | ノートの手口・主張 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | base | 0x89b50c91 | 0x49d7d4f1 | 1 | 1 | loop_pos1 | USDC+2.676 | （20 種以上） | 2.7e-05 | 0x28b54326 | DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・ 1 回 8.231609$ |
| 深掘り候補 | base | 0xb28ffbd2 | 0xfd68f92b | 1 | 1 | loop_pos1 | USDC+0.1166 | - | 3.9e-05 | 0xcc53d470 | LiquidateBorrow（Compound v2 フォーク）を繰り返す清算 1296 回 82.4313$ |
| 深掘り候補 | arbitrum | 0xe6dd0660 | 0x9902df35 | 1 | 1 | loop_pos1 | USDC+0.02709 | 0xf0cb2dc0 | 1.3e-05 | 0x56a83edd | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 48 回 2.7217$ |
| まねない見込み（片方向の売買・値動き持ち） | arbitrum | 0xa23a2df1 | 0x6a000f20 | 1 | 1 | swap1 | USDC+8122 | - | 4.3e-05 | 0xe3ead59e | multi-hop DEX swap (Uniswap v3-style Swa 1 回 8121.706$ |
| まねない見込み（片方向の売買・値動き持ち） | arbitrum | 0x056485d1 | 0xc2efa8c8 | 1 | 1 | swap1 | USDC+998.1 | - | 1.5e-05 | 0xd14cf380 | cross-venue USDC swap: multiple DEX pool 288 回 287443.615$ |
| まねない（公開ルーターでの売買） | base | 0xf4e5de6b | 0x278d858f | 3 | 2 | swap2 | USDC+272.4 | - | 4.6e-06 | 0xa00597a0 | Swap/LiquidationCall の receipt 観測（トークン純増 4 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | base | 0xea23e902 | 0x9ee35bf1 | 2 | 2 | swap2 | USDC+205.8 | 0xdcdd3a04 | 6.5e-06 | 0xc714e838 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 296282.7772$ |
| まねない（公開ルーターでの売買） | base | 0x3d8d2bbd | 0x278d858f | 1 | 1 | swap1 | USDC+144.4 | - | 1.3e-06 | 0xa00597a0 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 -2.4964$ |
| まねない見込み（片方向の売買・値動き持ち） | arbitrum | 0x69b70f97 | 0x9452ed6d | 1 | 1 | swap1 | USDC+109.5 | - | 2.1e-05 | 0xb61d27f6 | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 1 回 -8.8201$ |
| まねない（公開ルーターでの売買） | base | 0x25c29519 | 0x29be31e7 | 3 | 2 | swap2 | USDC+98.01 | - | 6.7e-06 | 0x00000002 | selector 0x00000002 x6（呼び出し先 0x29be31e7e 360 回 -1.7792$ |
| まねない（公開ルーターでの売買） | base | 0x3965d154 | 0x278d858f | 2 | 1 | swap1 | USDC+54.39 | - | 6.1e-07 | 0xa00597a0 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 -2.4809$ |
| まねない見込み（片方向の売買・値動き持ち） | base | 0x041e9e88 | 0x9ee35bf1 | 1 | 1 | swap1 | USDC+49.86 | - | 2.1e-06 | 0xc04b8d59 | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 49.8557$ |
| まねない（公開ルーターでの売買） | base | 0xd6c3db59 | 0x6131b5fa | 1 | 1 | swap1 | USDC+42.81 | - | 1e-05 | 0xe21fd0e9 | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 42.8115$ |
| まねない（公開ルーターでの売買） | arbitrum | 0x13b63a4b | 0x68b34658 | 1 | 1 | swap1 | USDT+24.88 | - | 2.8e-06 | 0x5ae401dc | cross-venue-split 型の候補: Swap tx の送信者トークン 1 回 1.7116$ |
| まねない見込み（片方向の売買・値動き持ち） | base | 0x8e3cecd7 | 0x50c4e75a | 1 | 1 | swap1 | USDbC+23.49 | - | 4.1e-06 | 0x2213bc0b | Uniswap v3 型のスワップ循環。同一 tx で3回以上スワップし、tx  1 回 23.49$ |
| まねない（公開ルーターでの売買） | base | 0xf27424c0 | 0x278d858f | 1 | 1 | swap1 | USDC+22.35 | - | 1.2e-06 | 0xa00597a0 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 -2.3532$ |
| まねない（公開ルーターでの売買） | base | 0x240655a8 | 0x278d858f | 1 | 1 | swap1 | USDC+19.09 | - | 1.1e-06 | 0xa00597a0 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 -2.1569$ |
| まねない見込み（片方向の売買・値動き持ち） | arbitrum | 0xbb0e68ad | 0xea845931 | 2 | 2 | swap2 | USDC+13.16 USDC.e-29.98 | 0x82af4944 | 5.4e-06 | 0x755f317c | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 29 回 -2.3515$ |
| まねない（公開ルーターでの売買） | base | 0xda4d8dc1 | 0x278d858f | 3 | 3 | swap3 | USDC+10.48 | 0x696f9436 | 3.8e-06 | 0xa00597a0 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 -7.4431$ |
| まねない見込み（片方向の売買・値動き持ち） | arbitrum | 0x9eedf4c6 | 0x1314858b | 1 | 1 | swap1 | USDC+9.604 | - | 5.5e-06 | 0xd3c9727c | DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・ 1 回 9.594309$ |
| まねない（公開ルーターでの売買） | arbitrum | 0x79246403 | 0xe592427a | 1 | 1 | swap1 | USDC+7.844 | - | 3.2e-06 | 0xdb3e2198 | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 65 回 -0.3496$ |
| まねない（公開ルーターでの売買） | arbitrum | 0x26758755 | 0xe592427a | 1 | 1 | swap1 | USDC+7.346 | - | 3.2e-06 | 0xdb3e2198 | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 6 回 6.8642$ |
| まねない（公開ルーターでの売買） | arbitrum | 0x777cd9a6 | 0xe592427a | 1 | 1 | swap1 | USDC+6.4 | - | 3.2e-06 | 0xdb3e2198 | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 57 回 -0.0344$ |
| まねない（公開ルーターでの売買） | base | 0x8e998d70 | 0x4752ba5d | 1 | 1 | swap1 | USDC+5 | - | 7e-07 | 0x8803dbee | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 5.0$ |
| まねない見込み（片方向の売買・値動き持ち） | base | 0xf33b46da | 0xf33b46da | 1 | 1 | swap1 | WETH+2 USDC-2741 | - | 5.2e-06 | 0x55ce8728 | cross-venue-split 型の候補: Swap tx の送信者トークン 1 回 2.4665$ |
| まねない見込み（片方向の売買・値動き持ち） | base | 0x190d2134 | 0x6994b96c | 3 | 3 | swap3 | WETH+1.853 | 0x3f5bf3ed | 2.1e-05 | 0xf7fbf03c | selector 0xf7fbf03c（全取引の流し見で検出）（呼び出し先 0x 6 回 1990.84$ |
| まねない（公開ルーターでの売買） | base | 0x902357c8 | 0x278d858f | 3 | 3 | swap3 | WETH+0.1018 | - | 7.5e-06 | 0xa00597a0 | Swap/LiquidationCall の receipt 観測（トークン純増 3 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | base | 0xed7404ac | 0x28da3356 | 2 | 2 | swap2 | USDC-55.18 WETH+0.03955 | - | 1.4e-05 | 0x11987aaf | two-sided ERC20 純増 − 実測ガス（片側・システム・大型は除外） 120 回 215.168$ |
| まねない（公開ルーターでの売買） | base | 0x68cdc74d | 0x278d858f | 1 | 1 | swap1 | WETH+0.03389 | - | 1.1e-06 | 0xa00597a0 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 -2.1384$ |
| まねない見込み（片方向の売買・値動き持ち） | base | 0x167be138 | 0x9ee35bf1 | 1 | 1 | swap1 | USDC+0.01595 | - | 1.5e-06 | 0xa026383e | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0159$ |
| まねない見込み（片方向の売買・値動き持ち） | base | 0xc46bbb85 | 0x698cb2b6 | 1 | 1 | swap1 | WETH+0.001914 | - | 1.3e-06 | 0xac9650d8 | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない（公開ルーターでの売買） | base | 0xecdb68c5 | 0x4752ba5d | 1 | 1 | swap1 | WETH+0.0001743 | - | 7.2e-07 | 0x791ac947 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 -1.4309$ |
| 答え待ち | arbitrum | 0xb1c7571c |  | 0 | 0 | - | - | - | 0 |  | 清算（Morpho Blue Liquidate）  |
| まねない見込み（片方向の売買・値動き持ち） | arbitrum | 0x129c7f15 | 0x96daa0b8 | 1 | 1 | swap1 | USDC-125 | 0x82af4944 | 2.4e-06 | 0x000000e7 | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 6 回 -1.0425$ |
| まねない見込み（片方向の売買・値動き持ち） | arbitrum | 0x728d299e | 0xac667799 | 1 | 1 | swap1 | USDC-50 | 0x6fbbbd8b | 3.4e-06 | 0xd2b50391 | selector 0xd2b50391（receipt の ERC20 純増×l 3 回 -0.2549$ |
| まねない見込み（片方向の売買・値動き持ち） | arbitrum | 0x7de358d2 | 0x96daa0b8 | 1 | 1 | swap1 | - | 0x912ce591 | 2.5e-06 | 0x000000e7 | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 04 回 -1.1196$ |
| まねない見込み（片方向の売買・値動き持ち） | arbitrum | 0xb896389b | 0xea845931 | 1 | 1 | swap1 | USDC-15 | 0x82af4944 | 2.6e-06 | 0x755f317c | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 6 回 -1.1423$ |
| まねない（公開ルーターでの売買） | arbitrum | 0xb918bb08 | 0x278d858f | 2 | 2 | swap2 | - | 0x82af4944 | 6.9e-06 | 0xa00597a0 | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 83 回 -2.956$ |
| まねない見込み（片方向の売買・値動き持ち） | arbitrum | 0xc3731ab6 | 0x00000000 | 1 | 1 | swap1 | - | 0x82af4944 | 7.5e-06 | 0x00000000 | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 1 回 -3.1433$ |
| 答え待ち | arbitrum | 0xc9bc5cab | 0x794a6135 | 1 | 0 | - | - | - | 0 |  | selector 0x8e19899e（全取引の流し見で検出）（呼び出し先 0x 1 回 8.85$ |
| まねない見込み（片方向の売買・値動き持ち） | arbitrum | 0xd7cca20c | 0x57f96440,0x6131b5fa | 2 | 2 | swap2 | - | 0x2f2a2543,0x82af4944 | 6.2e-05 | 0x3f0bde25,0xe21fd0e9 | multi-hop DEX swap (Uniswap v3-style Swa 2 回 1675.77$ |
| まねない（公開ルーターでの売買） | base | 0x1d548c6d | 0x6ff5693b | 3 | 3 | swap3 | USDC-41.23 | 0x14d6c649 | 4.4e-06 | 0x3593564c | selector 0x3593564c（全取引の流し見で検出）（呼び出し先 0x 4 回 1093.3$ |
| まねない（公開ルーターでの売買） | base | 0x2b329f3b | 0x6ff5693b | 1 | 1 | swap1 | - | 0x19640000 | 1.2e-06 | 0x3593564c | DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・ 1 回 3.990656$ |
| まねない見込み（片方向の売買・値動き持ち） | base | 0x2c2502a6 | 0xd434f6fd | 1 | 1 | swap1 | USDC-420.3 | 0x9d0e8f5b | 6.4e-06 | 0x381c7992 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 26.6249$ |
| まねない（公開ルーターでの売買） | base | 0x2da12089 | 0x6ff5693b | 1 | 1 | swap1 | USDC-85.49 | 0x07b3d902 | 1e-06 | 0x24856bc3 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 295.9615$ |
| まねない見込み（片方向の売買・値動き持ち） | base | 0x2ded5d49 | 0x00000000 | 3 | 3 | swap3 | - | 0xdcf51302 | 3.1e-05 | 0x2213bc0b | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 -1092.1242$ |
| まねない見込み（片方向の売買・値動き持ち） | base | 0x3ae66a51 | 0x9ee35bf1 | 2 | 1 | swap1 | USDC-159.8 | 0xdcdd3a04 | 2.7e-06 | 0xc714e838 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 141948.6123$ |
| まねない（公開ルーターでの売買） | base | 0x97e00b50 | 0x278d858f | 1 | 1 | swap1 | - | 0x2ae3f1ec | 1.3e-06 | 0xa00597a0 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 -2.5949$ |
| まねない（公開ルーターでの売買） | base | 0xa912e205 | 0x6ff5693b | 1 | 1 | swap1 | USDC-24.74 | 0x07b3d902 | 1.1e-06 | 0x24856bc3 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 -78.369$ |
| まねない（公開ルーターでの売買） | base | 0xb2da8a3a | 0x6ff5693b | 2 | 2 | swap2 | USDC-99.79 | 0x07b3d902 | 2e-06 | 0x24856bc3 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 330.612$ |
| 答え待ち | base | 0xcccb48a0 | 0x5f51ebfd | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 -3.6897$ |
| まねない（公開ルーターでの売買） | base | 0xcd8e51a9 | 0x278d858f | 1 | 1 | swap1 | USDC-64.19 | 0x3f5bf3ed | 1.3e-06 | 0xa00597a0 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 -2.4977$ |
| まねない（公開ルーターでの売買） | base | 0xcff8fc84 | 0x6ff5693b | 1 | 1 | swap1 | USDC-43.58 | 0x07b3d902 | 1e-06 | 0x24856bc3 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 129.3858$ |
| まねない（公開ルーターでの売買） | base | 0xe177cd5e | 0x2626664c | 1 | 1 | swap1 | - | 0xb20a4bd0 | 6.4e-07 | 0x5ae401dc | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない（公開ルーターでの売買） | base | 0xe26d7ea2 | 0x6ff5693b | 1 | 1 | swap1 | USDC-34.8 | 0x07b3d902 | 1e-06 | 0x24856bc3 | thin-pool backrun: 同一ブロック・同一プールで最初の Swap 0 回 126.5104$ |
| 答え待ち | base | 0xef5d0c66 | 0xef5d0c66 | 1 | 0 | - | - | - | 0 |  | selector 0x6d79630b（全取引の流し見で検出）（呼び出し先 0x 1 回 122.54$ |
| まねない見込み（片方向の売買・値動き持ち） | base | 0xfe29135a | 0x9ee35bf1 | 1 | 1 | swap1 | USDC-0.736 | 0xb2000000 | 2.4e-06 | 0xa026383e | DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・ 1 回 0.010974$ |
| 答え待ち | optimism | 0x000960bc | 0x000960bc | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 1 回 1.273788$ |
| 答え待ち | optimism | 0x0aa1bc58 |  | 1 | 0 | - | - | - | 0 |  | 同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+ 1 回 47.4589$ |
| 答え待ち | optimism | 0x151a4b8d | 0x1f5b4312 | 2 | 0 | - | - | - | 0 |  | bridged-asset thin-pool swap（V2/V3 Swap  2 回 4.8023$ |
| 答え待ち | optimism | 0x1d1143f9 | 0xf1f19934 | 1 | 0 | - | - | - | 0 |  | bridged-asset thin-pool swap（V2/V3 Swap  24 回 -0.0231$ |
| 答え待ち | optimism | 0x1faec72a | 0x1231deb6 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 1 回 0.000211$ |
| 答え待ち | optimism | 0x2101968b | 0x9ee35bf1 | 2 | 0 | - | - | - | 0 |  | bridged-asset thin-pool swap（V2/V3 Swap  2 回 0.0246$ |
| 答え待ち | optimism | 0x2575a7e3 | 0x6131b5fa | 3 | 0 | - | - | - | 0 |  | bridged-asset thin-pool swap（V2/V3 Swap  3 回 2.3362$ |
| 答え待ち | optimism | 0x42981436 | 0x00000000 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 1 回 27.887178$ |
| 答え待ち | optimism | 0x42e16d14 | 0x6131b5fa | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 1 回 0.037735$ |
| 答え待ち | optimism | 0x46f4aebd | 0x6131b5fa | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 1 回 4.7$ |
| 答え待ち | optimism | 0x479d2bfc | 0x9dda6ef3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じプールに反対方向の S 1 回 1.615089$ |
| 答え待ち | optimism | 0x5971a5ab | 0x5971a5ab | 1 | 0 | - | - | - | 0 |  | cross-venue-split 型の候補: Swap tx の送信者トークン 1 回 0.0642$ |
| 答え待ち | optimism | 0x69530679 |  | 1 | 0 | - | - | - | 0 |  | 同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+ 1 回 0.0032$ |
| 答え待ち | optimism | 0x7b4aab54 |  | 1 | 0 | - | - | - | 0 |  | 同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+ 1 回 1.2444$ |
| 答え待ち | optimism | 0x8312110f | 0xbb31c17b | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0014$ |
| 答え待ち | optimism | 0x98374401 | 0x98374401 | 3 | 0 | - | - | - | 0 |  | Swap tx の呼び出し先トークン正味増減（receipt の Transfe 1507 回 1992.0488$ |
| 答え待ち | optimism | 0xa2015d9c | 0xf1f19934 | 1 | 0 | - | - | - | 0 |  | bridged-asset thin-pool swap（V2/V3 Swap  24 回 -0.0237$ |
| 答え待ち | optimism | 0xca6f18fa |  | 3 | 0 | - | - | - | 0 |  | 同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+ 3 回 118534.2842$ |
| 答え待ち | optimism | 0xd5e5eadd | 0xd5e5eadd | 3 | 0 | - | - | - | 0 |  | bridged-asset thin-pool swap（V2/V3 Swap  3 回 3.9418$ |
| 答え待ち | optimism | 0xe507bca9 | 0xf75584ef | 3 | 0 | - | - | - | 0 |  | bridged-asset thin-pool swap（V2/V3 Swap  3 回 0.2944$ |
| 答え待ち | optimism | 0xe82343a1 |  | 1 | 0 | - | - | - | 0 |  | 同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+ 1 回 10618.2872$ |
| 答え待ち | optimism | 0xf5c29931 | 0x68b34658 | 3 | 0 | - | - | - | 0 |  | bridged-asset thin-pool swap（V2/V3 Swap  3 回 0.6932$ |
| 答え待ち | polygon | 0x03592c6f | 0x124fcfd1 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内の同プール反対方向 Swap 1 回 -0.1188$ |
| 答え待ち | polygon | 0x1aecf9f8 | 0xf31ac4e4 | 1 | 0 | - | - | - | 0 |  | cross-venue-split 型の候補: Swap tx の送信者トークン 1 回 0.0149$ |
| 答え待ち | polygon | 0x200cc7c6 | 0xdc264714 | 1 | 0 | - | - | - | 0 |  | legacy-stable lag: 旧版ステーブル（USDC.e/USDbC） 1 回 673.1507$ |
| 答え待ち | polygon | 0x299216e6 | 0x882df4b0 | 3 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内の同プール反対方向 Swap 3 回 -0.2165$ |
| 答え待ち | polygon | 0x2c2f2edd | 0x882df4b0 | 3 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内の同プール反対方向 Swap 3 回 -0.0444$ |
| 答え待ち | polygon | 0x42f404c0 | 0x124fcfd1 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内の同プール反対方向 Swap 1 回 -1.1262$ |
| 答え待ち | polygon | 0x435e777a | 0x882df4b0 | 3 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内の同プール反対方向 Swap 3 回 -0.0499$ |
| 答え待ち | polygon | 0x4d254a9b | 0x0f44b9d3 | 1 | 0 | - | - | - | 0 |  | swap/arb 系 tx の送信者トークン正味増減（receipt の Tra 1 回 42.3365$ |
| 答え待ち | polygon | 0x4f12ce3f | 0x8ca97f41 | 1 | 0 | - | - | - | 0 |  | swap/arb 系 tx の送信者トークン正味増減（receipt の Tra 1 回 2.0836$ |
| 答え待ち | polygon | 0x54517740 | 0x124fcfd1 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内の同プール反対方向 Swap 1 回 -0.0736$ |
| 答え待ち | polygon | 0x54c90912 | 0xa5e0829c | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 10.6614$ |
| 答え待ち | polygon | 0x5c127f90 | 0xdc264714 | 1 | 0 | - | - | - | 0 |  | legacy-stable lag: 旧版ステーブル（USDC.e/USDbC） 1 回 673.1543$ |
| 答え待ち | polygon | 0x5f51786a | 0x882df4b0 | 3 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内の同プール反対方向 Swap 3 回 -0.1006$ |
| 答え待ち | polygon | 0x64fc19dc | 0x8ca97f41 | 1 | 0 | - | - | - | 0 |  | swap/arb 系 tx の送信者トークン正味増減（receipt の Tra 1 回 7.6498$ |
| 答え待ち | polygon | 0x8020381f | 0x882df4b0 | 3 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内の同プール反対方向 Swap 3 回 -0.891$ |
| 答え待ち | polygon | 0x8b7e597e | 0x124fcfd1 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内の同プール反対方向 Swap 1 回 -0.1893$ |
| 答え待ち | polygon | 0x948da51d | 0x807cea2e | 1 | 0 | - | - | - | 0 |  | cross-venue-split 型の候補: Swap tx の送信者トークン 1 回 0.1406$ |
| 答え待ち | polygon | 0xa58cebe8 | 0xa5e0829c | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 1.1818$ |
| 答え待ち | polygon | 0xa7b0609c | 0xc332d4b4 | 1 | 0 | - | - | - | 0 |  | legacy-stable lag: 旧版ステーブル（USDC.e/USDbC） 0 回 -3.7183$ |
| 答え待ち | polygon | 0xb21e8ec8 | 0xb21e8ec8 | 1 | 0 | - | - | - | 0 |  | cross-venue-split 型の候補: Swap tx の送信者トークン 1 回 0.0766$ |
| 答え待ち | polygon | 0xb77a122a | 0xdc264714 | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 464.6518$ |
| 答え待ち | polygon | 0xb9a7f2b5 | 0x6e7a5faf | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内の同プール反対方向 Swap 1 回 -0.0326$ |
| 答え待ち | polygon | 0xc7ad6773 | 0xa5e0829c | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 1.5034$ |
| 答え待ち | polygon | 0xc863dc31 | 0x882df4b0 | 3 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内の同プール反対方向 Swap 3 回 -0.3843$ |
| 答え待ち | polygon | 0xca4cfc27 | 0xa5e0829c | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 7.261$ |
| 答え待ち | polygon | 0xce864107 | 0x565024ed | 1 | 0 | - | - | - | 0 |  | legacy-stable lag: 旧版ステーブル（USDC.e/USDbC） 1 回 3610.494$ |
| 答え待ち | polygon | 0xe66b1a6c | 0xf1d13aa3 | 2 | 0 | - | - | - | 0 |  | legacy-stable lag: 旧版ステーブル（USDC.e/USDbC） 3 回 28357.5077$ |

## 結論
- 仮説：**支持されない（この 53 送り主の範囲では）**。答えのある 53 送り主に、まねられる 1 取引の稼ぎ方は無かった。plausible は「売りで受け取った」ものを含むので、u_earner_verify の plausible だけで作り手に回さない。
- 答え待ちの 53 送り主（Optimism 22・Polygon 27 ほか）は、17:35 のやり直し依頼の答えが来たら `PYTHONUTF8=1 python tools/scout_batch_plausible.py` で同じ表を作り直す。
- 提案（サーバーの u_earner_verify へ、この役は触らない）：swap だけの取引（出たトークンと入ったトークンが別で、輪にならない）は plausible でなく「trade」と分けると、作り手の候補から外れる。
