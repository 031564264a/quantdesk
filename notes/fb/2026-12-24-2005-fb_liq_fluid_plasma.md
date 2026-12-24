# fb_liq_fluid_plasma：Plasma の Fluid の清算（新しい単位、2026-12-24 20:05、builder-pc）

額はどれも相手の受領書か、過去の状態での試算で、**未実現**。読んだのは公開 RPC（tools/rpc_quick.py、rpc.plasma.to）。

- 仮説：型 × チェーンの表の「Fluid Lending｜Plasma｜1,587 万ドル｜単位 無し」。同じ金庫の仕組みなので、Polygon の単位を写せば同じように取れる。
- 測定：下の表。
- 結論：**契約と計算は相手と同じ額を出すが、金額が小さく、ほとんどが次のブロックで取られる。** earner.md の 0e に沿って paper を作った。大きな稼ぎは見込まない。

## 確かめた番地
| もの | 番地 | 読み方 |
|---|---|---|
| Fluid の金庫の工場 | 0x324c5dc1fc42c7a4d43d92df1eba58a54d13bf2d | totalVaults() = 42。T1 型 27・TYPE 20000 が 14・40000 が 1 |
| Fluid DEX の工場 | 0x91716c4eda1fb55e84bf8b4c7085f84285c19085 | totalDexes() = 16 |
| 貸し手（Aave v3 の Pool） | 0x925a2a7214ed92428b5b1b090f80b25700095e12 | 手数料 5（0.05%）。flash 有効。残高 USDT0 2,657 万・USDe 2.09 億・WXPL 91 万・WETH 789 |
| Uniswap v3 の QuoterV2 | 0xaa52bb8110fe38d0d2d2af0b85c3a3ee622ca455 | factory() = 0xcb2436774c3e191c85056d248ef4260ce5f27a9d |
| Curve USDT0/USDe | 0x2d84d79c852f6842abe0304b70bbaa1506add457 | coins(0) = USDT0、coins(1) = USDe。49.1 万・22.8 万 |
| Curve USDT0/sUSDe | 0x1e8d78e9b3f0152d54d32904b7933f1cfe439df1 | coins(0) = USDT0、coins(1) = sUSDe |
| 無いもの | Morpho Blue（0xbbbb…ffcb）・別チェーンの QuoterV2（0x61ffe014…） | eth_getCode が空 |

## 市場の大きさ（いまの借金、金庫の slot 0）
- 表の 1,587 万ドルのほとんどは値動きの小さい組：sUSDai/USDT0 約 991 万・sUSDai/GHO 約 413 万。
- 値動きのある組は合計 約 13 万ドル：XAUt0/USDe 80,730・weETH/USDe 37,070・WETH/USDT0 9,192・XPL/USDe 4,866・WETH/USDe 1,760・weETH/USDT0 775・XPL/USDT0 50。ほかに weETH/WETH 29.3 WETH。

## 相手（12-04 14:48〜12-06 05:41 UTC、ブロック 39420000〜39559999）
- LogLiquidate 115 件（空の区間は 1 つのノードだけで確かめた）、金庫 6 個、取り手 6 者。0x8ef082b1 が 75 件、0xa8fcef0f が 27 件、0x4eaa59b8 と 0x7002fdf7 が 5 件ずつ。
- 受領書 115 件全部：手残り（ガスの後）の合計 約 232 ドル、平均 2.0 ドル、真ん中 0.07 ドル、0.05 ドル以上は 69 件。上位 5 件（どれも 0x7002fdf7）で 約 185 ドル。
  XPL は各清算の「返した額 ÷ 担保 ÷ 0.95」、WETH は 1,500 ドルで換算した推定。
- 直近 約 25 万ブロック（12-21〜12-24、約 3 日）：読めた 49 区間で 0 件、1 区間は断られた（空は 1 つのノードだけ）。

## 再現（1 つ前のブロック、単位の look・best_of と live/Contract.sol を state override で置いた eth_call）
| 金庫 | 相手のブロック | 純益（ドル） | 相手の残り |
|---|---|---|---|
| XPL/USDe 0x3996464c | 39448892 | +94.74 | 86.80 USDe ＋ 194.49 XPL − ガス 153.97 XPL |
| 同上 | 39448802 | +59.59 | 59.60 USDe − ガス 77.97 XPL |
| 同上 | 39449162 | +46.68（この時は 194.46 USDe 分が残っていて、0x7002fdf7 が 2 ブロックで半分ずつ、残りの 8.60 を 0x4eaa59b8 が取った） | 22.33 USDe − ガス 230.68 XPL |
| 同上 | 39449132 | +16.13 | 16.13 USDe − ガス 82.27 XPL |
| 同上 | 39450123 | +2.50 | 2.89 USDe（半分だけ） |
| XPL/USDT0 0xeaef5630 | 39448802 | +1.73 | 1.71 USDT0 − ガス 1.69 XPL |
| WETH/USDT0 0xeabbfca7 | 39449996 | +1.2132 | 1.2132 USDT0 − ガス 10.71 XPL |
| weETH/USDe 0x40d9b841 | 39449992 | +0.39 | 読み分けていない |
| WETH/USDT0 0xeabbfca7 | 39499633 | 1 つ前では開いていない | 0.52 USDT0 |

## 速さ（いちばんの弱み）
- 15 ドル以上の 12 件：1 ブロック前（約 1.2 秒）だけ開いていた 9 件、2 ブロック前から 1 件、1 ブロック前でもまだ 2 件。
- 上位の相手はガスに 78〜231 XPL（約 3〜9 ドル）を払って競っている。小口には 0.0005 XPL で取れた件もある。
- うちは 1 秒ごとに見て、依頼を送る係に渡す作り。先に着ける見込みは小さい。**勝率は未確認**（race_cum で測る）。

## 外した金庫と理由
- 配合の型 15 個（TYPE 20000 が 14・40000 が 1）：担保が Fluid DEX の持ち分で、liquidate の引数が違う。借金は 40000 の 1 個（GHO/USDT0 どうし、約 41.7 万持ち分）を除くと最大でも 約 992 USDT0・2.5 WETH。
- T1 型 27 個は全部見る。売り道があるかは単位が毎回調べ、無ければ no_route と数える。再現で売れたのは XPL・WETH・weETH の 3 つ。XAUt0（Uniswap v3 0.3%、2.6 XAUt0 と 5.7 万 USDT0）・sUSDai・sUSDe・USDai・syrupUSDT・wstUSR・reUSD はプールがあるだけで、**実際に売り切れるかは未確認**。

## 本番
- live/ を付けた（相手の残りは平均 2.0 ドルで 0.05 ドル以上。ただし真ん中は 0.07 ドル）。guarantor は atomic_revert。
- **共有の実行契約は使えない**：手残りの大半を占める XPL の金庫が、担保を native の XPL で送ってくる。共有の契約は native を受け取れない。
- 契約は fb_liq_fluid_poly から配合の型を外し、Morpho を Aave v3 の flashLoanSimple に替えたもの。見てほしい所：executeOperation（呼び手は Pool、始めたのは自分、実行中だけ、通貨と額が一致）。
- **live/ai_live.py の CASH と NATIVE_CG に plasma が無い**ので、足すまで送られない（触っていない）。要るのは WXPL・USDT0・WETH。
- 作った本人なので ai_reviewed.json には載せない。

## 次に見るもの
1. 成績表の fb_liq_fluid_plasma：vaults 27・errors・sec。サーバーの中継での動作は**未確認**。
2. 次の値下がりの日の replay_cum と race_cum。
