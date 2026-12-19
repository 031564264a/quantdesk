# 偵察のまとめ 2026-12-19 13:05 JST：u_earner_verify の plausible で台帳に無い送り主（全チェーン）

## 仮説
12-18 17:45 の回は plausible 690 件のうち 4 チェーンだけを見た。今は 1,291 件（ethereum 433・bsc 394・base 129・optimism 37・sonic 34・arbitrum 32・avalanche 32・polygon 31 ほか）に増えたので、全チェーンをまとめて仕分ければ、受領書の答えが来たときに読む順番が決まる。

## 測定（読むだけ。RPC は呼んでいない）
- 出典：wiki 12-19 12:45 JST 版の status/runner.scoreboard.json（u_earner_verify の cumulative：checked 3,789・plausible 1,291・no_profit 1,917・one_sided 459・own_funds 15・unverified 107）と、status/rpc_answers の成功した受領書の要約。道具は `tools/scout_batch_plausible.py --chains <28 チェーン>`。
- 台帳（notes/ledger）に無い送り主 **789**（bsc 302・ethereum 285・base 40・sonic 28・avalanche 26・robinhood 20 ほか）。証拠の取引は 答えあり 198・答え無し 1,150。
- 答え無し 1,150 のうち 1,129 は 12:45 の依頼（scout-20261219-1245-gather-*・retry-*）に入っている。残り 21 件を `scout-20261219-1305-plausible-ethereum`（19）・`-bsc`（2）に依頼した。
- 12-19 12:47 に出した依頼の答えは、この回の時点でまだ 0 件（wiki の最後の更新は 12:45 JST）。**未確認（答え待ち）**。

| 機械の判定 | 送り主 | 内訳 |
|---|---|---|
| 答え待ち | 616 | ethereum 251・bsc 192・base 39・sonic 28・robinhood 20 ほか（下の表には載せない。次の回にまた拾われる） |
| まねない見込み（片方向の売買・値動き持ち） | 130 | トークンを売って USDT・WBNB・WETH を受け取っただけ。その時の値段で差し引くので「増えた」に見える |
| まねない（公開ルーターでの売買） | 19 | Uniswap・PancakeSwap などの公開ルーター宛 |
| 深掘り候補（同じトークンが出て戻る輪で増えた） | 24 | 下で呼び出し先ごとに読んだ |

## 深掘り候補 24 を呼び出し先でまとめた（受領書の erc20_net＝測った値。ドル換算と純益は未確認）
| チェーン | 呼び出し先・関数 | 送り主 | 受領書の差し引き | 読み | 判定 |
|---|---|---|---|---|---|
| bsc | 0xb585639f・0x81dbb6c4 | 9 人（各 1 件） | WBNB +0.00001〜+0.008、ガス 0 | 9 人が同じ契約・同じ関数、全員ガス代 0（BSC のガス 0 の束）。1 件あたり 0.01〜5 ドル | まねない（資金のあるチェーンでない・1 件が小さい・束の入口が要る） |
| bsc | 0x57b70edd・0x07aba09d | 7 人（各 1 件） | USDT +8.5〜+42.4 と別のトークン 0x5c401134 も増える | 7 人が 1 回ずつ同じ関数を呼び、USDT とトークンを両方受け取る＝誰でも使う入口（引き出し・請求）の見込み。u_earner_verify の主張は −2〜+108 ドルでばらばら | まねない見込み（公開の入口。自分の預けの戻りの疑い） |
| ethereum | 0x4313c378・0x4d819a2a | 0x58850b7d（1 件） | CASH は増えず 0xf12cbb0b が増える | 流し見の当たり（12-18・19）ではこの呼び出し先に 17 人・22 件・合計 1,093 ドル（読んだ値）＝公開の入口 | まねない（公開の入口・受け取りが CASH でない） |
| base | （契約の作成）0x60806040 | 0x4ced7cf3 | USDC +158.26 と持分 0xbc6edb37 | notes/earners/base-0x4ced7cf3.md で測定済み：Silo v1 の清算。換金できない持分が残る | 既出（paper は bots/fb_liq_silo1_base。本番 1A の決まりでは送らない形） |
| bsc | 0x9cf27434・0x32806ebb（自分の契約）0xa28c0efa | 各 1 件 | WBNB +0.00003 | 同じ関数の 2 つの bot。1 件 0.02 ドルでガスと同じ程度 | まねない（薄い） |
| ethereum | 0x2acde165・0xff14e332 | 1 件 | WETH +0.000107、ガス 0.0001 ETH | 受け取りとガスがほぼ同じ | まねない（増えない） |
| bsc | 0x00000000…・0x2213bc0b／0x8aedd13e・0xb8192205 | 各 1 件 | USDT +0.02／CASH は増えない | 小さい・CASH でない | まねない |
| gnosis | 0x64fb4513・0x17994c44 | 0x14cca530（1 件、ノートは 84 回 2.55 ドル） | CASH は増えず 0xaf204776 が増える | 受け取りが CASH でない。84 回で 2.55 ドル | まねない（薄い・CASH でない） |

## 結論
- この回に仕分けた送り主：**789**（判定が付いたのは 173、答え待ち 616）。**まねる相手は 0**。
- 前の回（12-18 17:45）と同じ結果：plausible の大半は片方向の売買で、u_earner_verify の「plausible」は手口の証拠にならない。輪で増えた 24 件も、公開の入口・ガス 0 の束・1 件 0.02 ドルの薄い輪・既出の Silo 清算だった。
- 資金のあるチェーン（Base・Arbitrum・Polygon・Optimism）の 47 送り主は 46 が答え待ち。12:45 の依頼の答えが来たら同じ道具で読み直す。

## 判定が付いた 173 送り主（機械の判定のまま。上の表の読みが優先）
| 判定 | チェーン | 送り主 | 呼び出し先 | 証拠 | 答え | 種類 | 差し引き（安定・WETH） | 他に増えた | ガス(native) | 関数 | ノートの手口・主張 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | base | 0x4ced7cf3 |  | 1 | 1 | loop_pos1 | USDC+158.3 | 0xbc6edb37 | 1.8e-05 | 0x60806040 |   |
| 深掘り候補 | bsc | 0x9b2fdfb8 | 0x57b70edd | 1 | 1 | loop_pos1 | USDT+42.37 | 0x5c401134 | 0.00012 | 0x07aba09d | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -1.9934$ |
| 深掘り候補 | bsc | 0x068a1e54 | 0x57b70edd | 1 | 1 | loop_pos1 | USDT+33.91 | 0x5c401134 | 0.00013 | 0x07aba09d | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -1.5641$ |
| 深掘り候補 | bsc | 0xbab7e16d | 0x57b70edd | 1 | 1 | loop_pos1 | USDT+29.66 | 0x5c401134 | 0.00013 | 0x07aba09d | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -1.3051$ |
| 深掘り候補 | bsc | 0x4ea3c007 | 0x57b70edd | 1 | 1 | loop_pos1 | USDT+16.96 | 0x5c401134 | 0.00013 | 0x07aba09d | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.7589$ |
| 深掘り候補 | bsc | 0x0aa33a54 | 0x57b70edd | 1 | 1 | loop_pos1 | USDT+16.96 | 0x5c401134 | 0.00013 | 0x07aba09d | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.7788$ |
| 深掘り候補 | bsc | 0x7a946360 | 0x57b70edd | 1 | 1 | loop_pos1 | USDT+8.486 | 0x5c401134 | 0.00014 | 0x07aba09d | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 108.4649$ |
| 深掘り候補 | bsc | 0xa45a0dbd | 0x57b70edd | 1 | 1 | loop_pos1 | USDT+8.486 | 0x5c401134 | 0.00013 | 0x07aba09d | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.3944$ |
| 深掘り候補 | bsc | 0x1d2c6c2e | 0x00000000 | 1 | 1 | loop_pos1 | USDT+0.0208 | - | 0 | 0x2213bc0b | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0208$ |
| 深掘り候補 | bsc | 0xd3a7d338 | 0xb585639f | 1 | 1 | loop_pos1 | WBNB+0.00809 | 0x4482c489 | 0 | 0x81dbb6c4 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 9 回 19.5652$ |
| 深掘り候補 | bsc | 0x10fa3ab3 | 0xb585639f | 1 | 1 | loop_pos1 | WBNB+0.002843 | 0x4482c489 | 0 | 0x81dbb6c4 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 9 回 17.6791$ |
| 深掘り候補 | bsc | 0x0a5b11ea | 0xb585639f | 1 | 1 | loop_pos1 | WBNB+0.001336 | - | 0 | 0x81dbb6c4 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 1.7728$ |
| 深掘り候補 | bsc | 0x10b76c1f | 0xb585639f | 1 | 1 | loop_pos1 | WBNB+0.0009225 | - | 0 | 0x81dbb6c4 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 4 回 0.7142$ |
| 深掘り候補 | bsc | 0xaae28f3a | 0xb585639f | 1 | 1 | loop_pos1 | WBNB+0.0003463 | 0xd1c10e27 | 0 | 0x81dbb6c4 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.83$ |
| 深掘り候補 | bsc | 0x093e2b48 | 0xb585639f | 1 | 1 | loop_pos1 | WBNB+0.0002649 | - | 0 | 0x81dbb6c4 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.654$ |
| 深掘り候補 | bsc | 0xf4c093b4 | 0xb585639f | 1 | 1 | loop_pos1 | WBNB+0.0001141 | - | 0 | 0x81dbb6c4 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 2 回 0.0575$ |
| 深掘り候補 | ethereum | 0x2acde165 | 0x2acde165 | 1 | 1 | loop_pos1 | WETH+0.0001071 | - | 0.0001 | 0xff14e332 | Uniswap V2 系プールで同一ブロック内の逆方向 Swap（2 本目）によ 1 回 0.1486$ |
| 深掘り候補 | bsc | 0x9cf27434 | 0x9cf27434 | 1 | 1 | loop_pos1 | WBNB+3.593e-05 | 0xd2843f90 | 1.4e-05 | 0xa28c0efa | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.01$ |
| 深掘り候補 | bsc | 0x32806ebb | 0x32806ebb | 1 | 1 | loop_pos1 | WBNB+3.447e-05 | 0xd2843f90 | 1.6e-05 | 0xa28c0efa | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0103$ |
| 深掘り候補 | bsc | 0x9a83daa6 | 0xb585639f | 1 | 1 | loop_pos1 | WBNB+3.208e-05 | - | 0 | 0x81dbb6c4 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 3 回 0.0812$ |
| 深掘り候補 | bsc | 0x6a4c6ff0 | 0xb585639f | 1 | 1 | loop_pos1 | WBNB+1.455e-05 | 0xc4b5d8ab | 0 | 0x81dbb6c4 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0139$ |
| 深掘り候補 | bsc | 0xef197728 | 0x8aedd13e | 1 | 1 | loop_pos1 | - | 0x61a10e85 | 2e-05 | 0xb8192205 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0181$ |
| 深掘り候補 | ethereum | 0x58850b7d | 0x4313c378 | 2 | 1 | loop_pos1 | - | 0xf12cbb0b | 0.00021 | 0x4d819a2a | selector 0x4d819a2a（全取引の流し見で検出）（呼び出し先 0x 2 回 442.42$ |
| 深掘り候補 | gnosis | 0x14cca530 | 0x64fb4513 | 1 | 1 | loop_pos1 | - | 0xaf204776 | 0.037 | 0x17994c44 | bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プー 84 回 2.5547$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x454284bf | 0xce355440 | 3 | 3 | swap3 | USDT+1.301e+06 | - | 0.0002 | 0x8d7ef9bb | selector 0x8d7ef9bb（全取引の流し見で検出）（呼び出し先 0x 3 回 2066.55$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x9db87d30 | 0x87870bca | 3 | 3 | swap3 | USDT+2.713e+05 | 0x2260fac5,0xcbb7c000 | 0.00052 | 0x69328dec | selector 0x69328dec（全取引の流し見で検出）（呼び出し先 0x 11 回 2626.3$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x4273e465 | 0x87870bca | 3 | 3 | swap3 | USDT+8.192e+04 | - | 0.00019 | 0x69328dec | selector 0x69328dec（全取引の流し見で検出）（呼び出し先 0x 15 回 2596.06$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0xc3aa3a56 | 0x87870bca | 3 | 2 | swap2 | DAI+2e+04 | 0x2260fac5 | 0.00072 | 0x69328dec | selector 0x69328dec（全取引の流し見で検出）（呼び出し先 0x 13 回 2050.21$ |
| まねない（公開ルーターでの売買） | bsc | 0x266b7338 | 0x6131b5fa | 1 | 1 | swap1 | USDT+5133 | - | 0.0001 | 0xe21fd0e9 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 57.7229$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0xd70cb676 | 0xd70cb676 | 1 | 1 | swap1 | USDC+768.9 | - | 0.00035 | 0x34fcd5be | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 768.8979$ |
| まねない（公開ルーターでの売買） | ethereum | 0x5eb81de9 | 0x51c72848 | 1 | 1 | swap1 | USDT+754.4 | - | 5e-05 | 0x771d503f | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない（公開ルーターでの売買） | ethereum | 0xed8f7622 | 0x68b34658 | 1 | 1 | swap1 | USDC+530.4 | - | 4.4e-05 | 0x04e45aaf | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 530.3786$ |
| まねない（公開ルーターでの売買） | ethereum | 0x4502810f | 0x68b34658 | 1 | 1 | swap1 | USDT+510.4 | - | 9.7e-05 | 0x5ae401dc | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 510.4315$ |
| まねない（公開ルーターでの売買） | ethereum | 0xd02df3c8 | 0xe592427a | 1 | 1 | swap1 | USDC+459.7 | - | 3.7e-05 | 0xdb3e2198 | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 459.7343$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x66c6778d | 0xe4169852 | 1 | 1 | swap1 | USDC+382.5 WETH-0.2648 | - | 2.5e-05 | 0x00000000 | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x99b6eaea | 0x10ed43c7 | 1 | 1 | swap1 | USDT+276.5 | - | 0.00015 | 0x38ed1739 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -1.2367$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x093ac82e | 0x07964f13 | 1 | 1 | swap1 | USDT+181.5 | - | 9.2e-05 | 0x0dc4bdae | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0061$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x9f842adb | 0x2fba633d | 3 | 1 | swap1 | USDT+177.5 WBNB-0.3964 | - | 7.6e-06 | 0x50e003be | selector 0x50e003be（全取引の流し見で検出）（呼び出し先 0x 3 回 3.67$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x1964b0cf | 0xbde91d62 | 1 | 1 | swap1 | USDT+128.9 | - | 2.4e-05 | 0xadd830ea | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.1986$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x2018a354 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+112 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0231$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xd0d6b863 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+111.8 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0482$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x863e94c0 | 0xd9c500df | 3 | 1 | swap1 | USDT+110.9 | - | 5.6e-05 | 0x24856bc3 | selector 0x24856bc3（全取引の流し見で検出）（呼び出し先 0x 8 回 19.33$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xbec592c0 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+94.04 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.3644$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x7c654554 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+94.02 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.3596$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xab72eb7b | 0x10ed43c7 | 1 | 1 | swap1 | USDT+93.99 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.3974$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x091fd4f3 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+93.97 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.3403$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xf1149b18 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+93.94 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.3441$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xfa4ce731 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+93.94 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.398$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x14a1e567 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+93.86 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.3598$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xc1f613e5 | 0xc1f613e5 | 1 | 1 | swap1 | USDT+93.7 | - | 4e-05 | 0x34fcd5be | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0891$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x0cea272b | 0x10ed43c7 | 1 | 1 | swap1 | USDT+93.32 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0086$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xb800a3b8 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+93.29 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.02$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x0b2b31fc | 0x10ed43c7 | 1 | 1 | swap1 | USDT+90.57 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0492$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xfac8f63b | 0x07964f13 | 1 | 1 | swap1 | USDT+87.31 | - | 2.6e-05 | 0x0dc4bdae | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 87.3107$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x07c790a8 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+85.72 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0955$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xd48c5aef | 0x10ed43c7 | 1 | 1 | swap1 | USDT+85.65 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0692$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x54bac2a2 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+85.42 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0144$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x68fdf574 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+84.32 | - | 1e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.1251$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xebc079f3 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+84.27 | - | 1e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.1362$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x306cd1b6 | 0xafce9b3e | 2 | 2 | swap2 | USDT+83.88 | - | 0.00011 | 0x27772d13 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 2 回 19.8168$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xd28e20f3 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+82.61 | - | 1e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.098$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xf1ce11d8 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+81.53 | - | 1.4e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.274$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x94bd0d01 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+80.94 | - | 1e-05 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0232$ |
| まねない（公開ルーターでの売買） | ethereum | 0x17f50000 | 0x66a9893c | 1 | 1 | swap1 | USDC+64.82 | - | 2.4e-05 | 0x3593564c | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 64.8187$ |
| まねない（公開ルーターでの売買） | ethereum | 0xe947edbd | 0x66a9893c | 3 | 2 | swap2 | USDT+62.58 | 0x600d601d | 6.9e-05 | 0x3593564c | selector 0x3593564c（全取引の流し見で検出）（呼び出し先 0x 25 回 9342.37$ |
| まねない（公開ルーターでの売買） | ethereum | 0x3bf118ad | 0x66a9893c | 1 | 1 | swap1 | USDC+38.31 | - | 4.3e-05 | 0x3593564c | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 38.3114$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x3249d8ea | 0x3508dca9 | 1 | 1 | swap1 | USDC+25.62 | - | 7e-05 | 0x0b3f5cf9 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 1.0315$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x4d913b73 | 0x6fe3f898 | 1 | 1 | swap1 | USDT+23.94 | - | 4.6e-05 | 0xf2ae5af1 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0032$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xb65add2b | 0x02dffc1c | 1 | 1 | swap1 | USDT+21.38 | - | 3e-05 | 0xb70510f6 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 2.9274$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xc9e45985 | 0xacce36f5 | 1 | 1 | swap1 | USDT+12.33 | - | 0.00017 | 0x27772d13 | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 12.3349$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xfda48b7b | 0x10ed43c7 | 1 | 1 | swap1 | USDT+10.74 | - | 4.7e-06 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0335$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xeb90cef4 | 0xe971d5fc | 1 | 1 | swap1 | USDT+10.32 | - | 4.2e-05 | 0x27772d13 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0048$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x75dd4a99 | 0xdd4649f6 | 1 | 1 | swap1 | USDT+9.809 | - | 1.2e-05 | 0x542502ba | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 9.8089$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x9b26fe6e | 0xe5782a49 | 1 | 1 | swap1 | USDT+9 | 0xbb2a4fea,0xd493930f | 0.00023 | 0x37bdc99b | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 9.3134$ |
| まねない（公開ルーターでの売買） | ethereum | 0x7194f393 | 0x51c72848 | 1 | 1 | swap1 | WETH+6.168 | - | 4.6e-05 | 0x771d503f | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x013286a7 | 0xbde91d62 | 1 | 1 | swap1 | USDT+6.15 | - | 2.9e-05 | 0xadd830ea | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0128$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xad6ca188 | 0x10ed43c7 | 1 | 1 | swap1 | USDT+4.702 | - | 4.7e-06 | 0x5c11d795 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.013$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x426d24d8 | 0xbde91d62 | 1 | 1 | swap1 | USDT+3.649 | - | 2.9e-05 | 0xadd830ea | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0088$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x6dfb7a80 | 0x07964f13 | 1 | 1 | swap1 | USDT+3.162 | - | 2.6e-05 | 0x0dc4bdae | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0111$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x580284a5 | 0xbde91d62 | 1 | 1 | swap1 | USDT+2.954 | - | 2.9e-05 | 0xadd830ea | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.011$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xcfbfda44 | 0x10ed43c7 | 1 | 1 | swap1 | WBNB+2.583 | - | 5.2e-06 | 0x791ac947 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 162.9137$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x5bb03182 | 0xe971d5fc | 1 | 1 | swap1 | USDT+2.48 | - | 3.5e-05 | 0x27772d13 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0038$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x9d75fd28 | 0xc372bbd0 | 1 | 1 | swap1 | USDT+1.068 | - | 7.2e-05 | 0x9265bb9d | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない（公開ルーターでの売買） | bsc | 0xabd63841 | 0xf09bef60 | 3 | 1 | swap1 | USDT-67.57 WBNB+0.3347 | 0x6261963e | 2.6e-05 | 0xead6f976 | selector 0xead6f976（全取引の流し見で検出）（呼び出し先 0x 46 回 3033.04$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x0656721c | 0x10ed43c7 | 1 | 1 | swap1 | WBNB+0.3168 | - | 5.2e-06 | 0x791ac947 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.9858$ |
| まねない見込み（片方向の売買・値動き持ち） | gnosis | 0x1f3089ae | 0x4f54dd2f | 1 | 1 | swap1 | USDC+0.1786 | - | 6.9e-06 | 0x414bf389 | bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プー 84 回 0.1962$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x29086c79 | 0x10ed43c7 | 1 | 1 | swap1 | WBNB+0.166 | - | 5.2e-06 | 0x791ac947 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 1.6562$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xa1215ee6 | 0x10ed43c7 | 1 | 1 | swap1 | WBNB+0.1655 | - | 5.2e-06 | 0x791ac947 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 3.8896$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x29969301 | 0x1de460f3 | 3 | 1 | swap1 | WBNB+0.1559 | - | 4.7e-05 | 0x4d819a2a | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 4 回 88.8732$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x59145fdd | 0xeff6cb8b | 3 | 1 | swap1 | WETH+0.1433 USDC-204.6 | - | 5.8e-06 | 0x92928cad | selector 0x92928cad（全取引の流し見で検出）（呼び出し先 0x 9 回 26.88$ |
| まねない（公開ルーターでの売買） | bsc | 0xb357b2e5 | 0xf09bef60 | 3 | 1 | swap1 | WBNB+0.1313 | - | 1.9e-05 | 0xead6f976 | selector 0xead6f976（全取引の流し見で検出）（呼び出し先 0x 8 回 21.82$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x3eb07207 | 0x1bec154e | 1 | 1 | swap1 | WBNB+0.1299 | - | 7.2e-05 | 0x8cb3e119 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.785$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xc88cedeb | 0xe2ce6ab8 | 1 | 1 | swap1 | WBNB+0.1047 | - | 1.7e-05 | 0xef7ec2e7 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 10.1902$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x5dddff2e | 0x1de460f3 | 1 | 1 | swap1 | WBNB+0.1011 | - | 0.0001 | 0x4d819a2a | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 16.6185$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xc2772864 | 0x1de460f3 | 1 | 1 | swap1 | WBNB+0.09443 | - | 2.7e-05 | 0x4d819a2a | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.1649$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x44d38b49 | 0x10ed43c7 | 1 | 1 | swap1 | WBNB+0.09238 | - | 5.6e-06 | 0x18cbafe5 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 4.6582$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x0da8687b | 0x3508dca9 | 1 | 1 | swap1 | WBNB+0.09055 | - | 0.00011 | 0x0b3f5cf9 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 13.8144$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xa10a610b | 0x1de460f3 | 1 | 1 | swap1 | WBNB+0.09046 | - | 0.0001 | 0x4d819a2a | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 13.8718$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0xe49bcc0c | 0xa72cdaa0 | 1 | 1 | swap1 | WETH+0.07949 | - | 8.9e-06 | 0x00000004 | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x61a71b8e | 0xbbadbaea | 1 | 1 | swap1 | WETH+0.07199 | - | 2.5e-05 | 0xa9f4c050 | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 215.974$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x8d948db4 | 0x1de460f3 | 1 | 1 | swap1 | WBNB+0.07012 | - | 5.9e-05 | 0x4d819a2a | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 11.1583$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x17eb32d9 | 0x1de460f3 | 1 | 1 | swap1 | WBNB+0.06919 | - | 0.00049 | 0x4d819a2a | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 11.9108$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x1240953d | 0x00000046 | 1 | 1 | swap1 | WETH+0.06188 | - | 5.8e-06 | 0xf6100196 | selector 0xf6100196（全取引の流し見で検出）（呼び出し先 0x 1 回 25.8$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xade13b19 | 0x1de460f3 | 1 | 1 | swap1 | WBNB+0.05566 | - | 2e-05 | 0x4d819a2a | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x7f7910e1 | 0x13f4ea83 | 1 | 1 | swap1 | WBNB+0.0556 | - | 3.3e-05 | 0x5ae401dc | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 4.9689$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0xc3ab4b97 | 0xba412d8b | 1 | 1 | swap1 | WETH+0.05402 | - | 0.00076 | 0x39ecce49 | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x98dbea0f | 0x9689992f | 2 | 1 | swap1 | WBNB+0.05229 | - | 5.2e-05 | 0x3e0f9c3c | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 2 回 19.1658$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x05b1f86f | 0x10ed43c7 | 1 | 1 | swap1 | WBNB+0.0515 | - | 5.5e-06 | 0x18cbafe5 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.7395$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x31bbb220 | 0xe2ce6ab8 | 1 | 1 | swap1 | WBNB+0.04862 | - | 1.7e-05 | 0xef7ec2e7 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 5.1876$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x8f58efd6 | 0x00000000 | 1 | 1 | swap1 | WETH+0.03922 | - | 0.0019 | 0x1dcd4dad | multi-hop DEX swap（Swap ログ 平均 2.0 件の tx） 1 回 51.595896$ |
| まねない（公開ルーターでの売買） | bsc | 0x7c869363 | 0x278d858f | 1 | 1 | swap1 | WBNB+0.03849 | - | 7.8e-06 | 0x0dac3134 | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xca1ecd7b | 0x00000832 | 1 | 1 | swap1 | WBNB+0.02756 | - | 2.8e-05 | 0x37dcd323 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.7946$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xc04ccc3e | 0x1de460f3 | 1 | 1 | swap1 | WBNB+0.02367 | - | 2.9e-05 | 0x4d819a2a | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 1.4546$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x9a67f4c4 | 0xbde91d62 | 1 | 1 | swap1 | USDT+0.01172 | - | 2.2e-05 | 0xadd830ea | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0033$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xb6277a70 | 0x10ed43c7 | 1 | 1 | swap1 | WBNB+0.009573 | - | 5.2e-06 | 0x791ac947 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0166$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x9df79aa6 | 0x1de460f3 | 1 | 1 | swap1 | WBNB+0.009547 | - | 1.1e-05 | 0x4d819a2a | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.5718$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xbf5cafbb | 0x1de460f3 | 1 | 1 | swap1 | WBNB+0.008913 | - | 2.8e-05 | 0x4d819a2a | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.5356$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xd180bdeb | 0x1de460f3 | 1 | 1 | swap1 | WBNB+0.008557 | - | 2.8e-05 | 0x4d819a2a | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.5176$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x5bf99972 | 0x1de460f3 | 1 | 1 | swap1 | WBNB+0.007989 | - | 2.8e-05 | 0x4d819a2a | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x04493c0a | 0x10ed43c7 | 1 | 1 | swap1 | WBNB+0.006112 | - | 5.5e-06 | 0x18cbafe5 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0883$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x27e16115 | 0x27e16115 | 1 | 1 | swap1 | WBNB+0.00317 | - | 1.3e-05 | 0x762d2fd7 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0104$ |
| まねない見込み（片方向の売買・値動き持ち） | abstract | 0x2f6adc1c | 0x2f6adc1c | 1 | 1 | swap1 | - | 0x00000000 | 3e-05 | 0x8f0273a9 | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | abstract | 0x44ede98f | 0x44ede98f | 1 | 1 | swap1 | - | 0x00000000 | 3.2e-05 | 0x8f0273a9 | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | abstract | 0xf253f07f | 0xe1b076ea | 1 | 1 | swap1 | - | 0x00000000,0x3439153e | 1.1e-05 | 0x3593564c | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | avalanche | 0x00e7478e | 0xf01449c0 | 1 | 1 | swap1 | - | 0xb31f66aa | 0.0028 | 0xe21fd0e9 | thin-pool backrun: 同一ブロック内で同プールに反対方向の Sw 295 回 -649.4772$ |
| まねない（公開ルーターでの売買） | avalanche | 0x01f61984 | 0x278d858f | 3 | 2 | swap2 | - | 0xa7d7079b | 0.0018 | 0x95435ac9 | selector 0x95435ac9（呼び出し先 0x278d858f05b9 180 回 -0.883614$ |
| まねない見込み（片方向の売買・値動き持ち） | avalanche | 0x063cb8d9 | 0x5a49cf5e | 1 | 1 | swap1 | - | 0xb97ef9ef | 0.0035 | 0x4d004961 | bridged-asset-lag 型の Swap 送信者（0x0 からの mi 0 回 170.7029$ |
| まねない（公開ルーターでの売買） | avalanche | 0x09d81931 | 0x278d858f | 2 | 2 | swap2 | - | 0xb31f66aa | 0.0027 | 0xa00597a0 | selector 0xa00597a0（呼び出し先 0x278d858f05b9 120 回 -0.871437$ |
| まねない見込み（片方向の売買・値動き持ち） | avalanche | 0x12645e24 | 0x5ca00901 | 1 | 1 | swap1 | - | 0xb31f66aa | 0.00096 | 0xa026383e | thin-pool backrun: 同一ブロック内で同プールに反対方向の Sw 340 回 -1435.7825$ |
| まねない見込み（片方向の売買・値動き持ち） | avalanche | 0x30b2b3b6 | 0xc4729e56 | 3 | 2 | swap2 | - | 0x9702230a | 0.0084 | 0x6bf2df86 | bridged-asset-lag 型の Swap 送信者（0x0 からの mi 0 回 61.3074$ |
| まねない見込み（片方向の売買・値動き持ち） | avalanche | 0x350945b3 | 0x350945b3 | 1 | 1 | swap1 | - | 0xb31f66aa | 0.0014 | 0xf1389899 | cross-venue-split 型の候補: Swap tx の送信者トークン 1 回 0.71$ |
| まねない見込み（片方向の売買・値動き持ち） | avalanche | 0x3c409d93 | 0xb4315e87 | 1 | 1 | swap1 | - | 0x9702230a | 0.0025 | 0x2a443fae | bridged-asset-lag 型の Swap 送信者（0x0 からの mi 0 回 31.6861$ |
| まねない（公開ルーターでの売買） | avalanche | 0x86d99170 | 0x278d858f | 2 | 2 | swap2 | - | 0x9702230a | 0.0025 | 0xa00597a0 | selector 0xa00597a0（呼び出し先 0x278d858f05b9 120 回 -0.820405$ |
| まねない見込み（片方向の売買・値動き持ち） | avalanche | 0x897fd197 | 0x60ae616a | 2 | 2 | swap2 | - | 0xb31f66aa,0xb97ef9ef | 0.0025 | 0x38ed1739 | Swap tx の送信者トークン正味増減（receipt の Transfer  2 回 0.0788$ |
| まねない見込み（片方向の売買・値動き持ち） | avalanche | 0x94e4ff19 | 0xf01449c0 | 1 | 1 | swap1 | - | 0xb31f66aa | 0.0018 | 0x2d059141 | thin-pool backrun: 同一ブロック内で同プールに反対方向の Sw 288 回 -3.0418$ |
| まねない見込み（片方向の売買・値動き持ち） | avalanche | 0xa5ca6bea | 0x20bb82bb | 3 | 3 | swap3 | - | 0xb31f66aa | 0.0051 | 0x6c68385c | selector 0x6c68385c（呼び出し先 0x20bb82bb7700 240 回 -2.247586$ |
| まねない見込み（片方向の売買・値動き持ち） | avalanche | 0xbd7882ab | 0x2e587b9e | 1 | 1 | swap1 | - | 0xb97ef9ef | 0.0035 | 0x452d744c | thin-pool backrun: 同一ブロック内で同プールに反対方向の Sw 287 回 -21.6146$ |
| まねない（公開ルーターでの売買） | avalanche | 0xc22b8d72 | 0x278d858f | 2 | 2 | swap2 | - | 0xb31f66aa | 0.0025 | 0xa00597a0 | selector 0xa00597a0（呼び出し先 0x278d858f05b9 120 回 -0.839853$ |
| まねない（公開ルーターでの売買） | avalanche | 0xc4e1fbe8 | 0x278d858f | 3 | 2 | swap2 | - | 0xb31f66aa,0xb97ef9ef | 0.0054 | 0xa00597a0 | selector 0xa00597a0（呼び出し先 0x278d858f05b9 180 回 -2.60936$ |
| まねない（公開ルーターでの売買） | avalanche | 0xc63b4ca1 | 0x278d858f | 3 | 3 | swap3 | - | 0xb97ef9ef | 0.003 | 0xa00597a0 | selector 0xa00597a0（呼び出し先 0x278d858f05b9 180 回 -1.004403$ |
| まねない見込み（片方向の売買・値動き持ち） | avalanche | 0xd90d7180 | 0xff0855a9 | 1 | 1 | swap1 | - | 0xb31f66aa | 0.0057 | 0xe21fd0e9 | thin-pool backrun: 同一ブロック内で同プールに反対方向の Sw 298 回 -31.2498$ |
| まねない見込み（片方向の売買・値動き持ち） | avalanche | 0xe5d2d74a | 0xfae3f424 | 1 | 1 | swap1 | - | 0xb31f66aa | 0.0054 | 0x44b5b37b | thin-pool backrun: 同一ブロック内で同プールに反対方向の Sw 311 回 -418.6247$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x033a579a | 0x27f24035 | 1 | 1 | swap1 | - | 0x205812cd | 3.5e-05 | 0x8ecc2e3e | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 83.3686$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x165d3c14 | 0xaaaaab5a | 1 | 1 | swap1 | - | 0x4902c5eb | 1.9e-05 | 0x658ea431 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0041$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x175217e7 | 0x8366a748 | 1 | 1 | swap1 | USDT-43.31 | 0xcae117ca | 9.5e-05 | 0xc7084a38 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0822$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x2e1fc13e | 0x80ebbd93 | 1 | 1 | swap1 | - | 0xbe82f766 | 0.00014 | 0xbe003609 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 3.7766$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x32419a01 | 0x8366a748 | 1 | 1 | swap1 | USDT-85.71 | 0xcae117ca | 6.5e-05 | 0xc7084a38 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.147$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x3dff7143 | 0x606d6c56 | 1 | 1 | swap1 | - | 0x431a3bee | 4.5e-05 | 0x2d0c98ca | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 2.1862$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x606d6c56 | 0x27f24035 | 1 | 1 | swap1 | - | 0x205812cd | 1.8e-05 | 0x2d0c98ca | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 119.7512$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x7e67bb21 | 0x3d90f66b | 1 | 1 | swap1 | - | 0x1d2f0da1 | 0 | 0x47ee97ff | cross-venue-split 型の候補: Swap tx の送信者トークン 1 回 3.1764$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xd2270bcc | 0xaaaaab5a | 1 | 1 | swap1 | - | 0x4902c5eb | 1.9e-05 | 0x658ea431 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0059$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xe1120ed0 | 0xaaaaab5a | 1 | 1 | swap1 | - | 0x4902c5eb | 1.9e-05 | 0x658ea431 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0049$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xe7cd22dd | 0xe2fa480b | 3 | 1 | swap1 | USDT-272.8 WBNB-0.2705 | 0x5dbde81f,0x6907a598,0x9dc44ae5 | 3e-05 | 0x67656e33 | selector 0x67656e33（全取引の流し見で検出）（呼び出し先 0x 92 回 2604.81$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xeff52132 | 0xaaaaab5a | 1 | 1 | swap1 | - | 0x4902c5eb | 1.9e-05 | 0x658ea431 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0045$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xfb22337f | 0xaaaaab5a | 1 | 1 | swap1 | - | 0x4902c5eb | 2e-05 | 0x658ea431 | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0123$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0xfe49c355 | 0xfed7802c | 3 | 1 | swap1 | - | 0x3b4de3c7 | 2.1e-05 | 0x795338bf | selector 0x795338bf（全取引の流し見で検出）（呼び出し先 0x 12 回 1207.01$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x0c6ac3fc | 0xaa0c3f5f | 3 | 1 | swap1 | - | 0x4e3fbd56,0x62b9c735,0xd533a949,0xf939e0a0 | 0.00031 | 0x2e1a7d4d | selector 0x2e1a7d4d（全取引の流し見で検出）（呼び出し先 0x 3 回 314.43$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x0e399c44 | 0x6a000f20 | 3 | 1 | swap1 | USDC-40.33 | 0x75e2fc69 | 6.8e-05 | 0xe3ead59e | selector 0xe3ead59e（全取引の流し見で検出）（呼び出し先 0x 4 回 9.47$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x17a08437 | 0xbc1d9760 | 1 | 1 | swap1 | - | 0x1f38d22f | 2.1e-05 | 0xd984396a | Uniswap V2 系プールで同一ブロック内の逆方向 Swap（2 本目）によ 1 回 48.5396$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x205d528d | 0xbc1d9760 | 3 | 1 | swap1 | USDT-44.51 | 0x4d052859 | 1.4e-05 | 0xd984396a | selector 0xd984396a（全取引の流し見で検出）（呼び出し先 0x 4 回 215.64$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x430babb8 | 0x8feab81d | 3 | 3 | swap3 | WETH-0.00995 USDC-6.93 | 0xebd9d99a | 0.00024 | 0x0c307f76 | selector 0x0c307f76（全取引の流し見で検出）（呼び出し先 0x 10 回 2047.92$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x447a09bf | 0x447a09bf | 1 | 1 | swap1 | - | 0x55c1b6e4 | 3.4e-05 | 0xe9ae5c53 | selector 0xe9ae5c53（全取引の流し見で検出）（呼び出し先 0x 1 回 66.3$ |
| まねない（公開ルーターでの売買） | ethereum | 0x50dcb3f5 | 0x51c72848 | 1 | 1 | swap1 | WETH-0.2272 | 0x51491077 | 6.2e-05 | 0x771d503f | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x5d0cd265 | 0xbc1d9760 | 2 | 1 | swap1 | USDT-44.51 | 0x4d052859 | 1.4e-05 | 0xd984396a | selector 0xd984396a（全取引の流し見で検出）（呼び出し先 0x 2 回 187.17$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x63550db0 | 0x00000000 | 1 | 1 | swap1 | USDT-2000 | 0x04acaf8d | 9.2e-05 | 0x2213bc0b | Uniswap V2 系プールで同一ブロック内の逆方向 Swap（2 本目）によ 1 回 1921.3136$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x86d7e1c6 | 0x709de0b9 | 1 | 1 | swap1 | USDC-80 | 0x69825081 | 0.00054 | 0xd3e2885c | Uniswap V2 系プールで同一ブロック内の逆方向 Swap（2 本目）によ 1 回 78.5636$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0xb18ee231 | 0x43f3c246 | 3 | 3 | swap3 | USDT-2187 WETH-4.954 USDC-1.059e+04 | 0x2260fac5,0x72dfb2e4 | 0.0018 | 0xcf15df9e | selector 0xcf15df9e（全取引の流し見で検出）（呼び出し先 0x 13 回 1506.38$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0xd9322e61 | 0x00000000 | 2 | 2 | swap2 | USDT-4551 | 0x04acaf8d | 0.00092 | 0x2213bc0b | Uniswap V2 系プールで同一ブロック内の逆方向 Swap（2 本目）によ 2 回 4455.063$ |
| まねない見込み（片方向の売買・値動き持ち） | gnosis | 0x08bb17cf | 0x077240a4 | 1 | 1 | swap1 | - | 0x2a22f9c3 | 0.006 | 0xc8b8d4b4 | thin-pool backrun: 同一ブロック内の同プール反対方向 Swap 1 回 0.4792$ |
| まねない見込み（片方向の売買・値動き持ち） | gnosis | 0x31b28e8a | 0xdbf14bce | 1 | 1 | swap1 | - | 0x17712762 | 0.0032 | 0xb61d27f6 | thin-pool backrun: 同一ブロック内の同プール反対方向 Swap 1 回 0.102$ |
| まねない見込み（片方向の売買・値動き持ち） | gnosis | 0xe42d5add | 0x47b485c3 | 1 | 1 | swap1 | - | 0xaf204776 | 6.3e-07 | 0xaf92b09d | selector 0xaf92b09d（全取引の流し見で検出）（呼び出し先 0x 1 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | hemi | 0x97c3f474 | 0xb5ce4ab8 | 2 | 1 | swap1 | - | 0x99e3de38 | 7.1e-07 | 0x4e86ba3c | Swap/LiquidationCall の receipt 観測（トークン純増 2 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | ink | 0x90041b57 | 0x2816cf15 | 1 | 1 | swap1 | - | 0x2d270e68 | 1.9e-07 | 0x69328dec | selector 0x69328dec（全取引の流し見で検出）（呼び出し先 0x 1 回 2.37$ |
