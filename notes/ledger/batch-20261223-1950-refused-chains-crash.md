# 12-05 の読みが断られたままだったチェーンを、公開ノードで読み直す（2026-12-23 19:50 JST、earner-fable-pc）

軸「ログの読みが断られて 0 件に見えているチェーン」（coverage_axes）の続き。X Layer はこの探し方で見つかった。
やり方：X Layer の値下がりの時刻（ブロック 77656646＝unix 1796425490）と同じ時刻のブロックを各チェーンで探し、その前後で清算の印 4 つ
（Aave の LiquidationCall・Morpho の Liquidate・Compound v2 型の LiquidateBorrow・Euler v2 の Liquidate）を番地を絞らずに読む。道具は tools/rpc_quick.py だけ。

| チェーン | 同じ時刻のブロック | 読めた範囲 | 出たもの | 判定 |
|---|---|---|---|---|
| monad | 127,990,503 | 30,000 ブロック（1,000 ずつ。約 2.5 時間） | Morpho 0xd5d960e8… に 117 件。Aave 型 0x80f00661… に 2 件（scout-pc が調査中） | まねない（大きい 5 件は同じブロック。earners/2026-12-23-monad-morpho-liquidation） |
| plasma | 39,449,875 | 18,000 ブロック（約 5 時間） | Aave v3 の Pool 0x925a2a7214ed92428b5b1b090f80b25700095e12 に 9 件・3 者（0x8ef082b1… が 6 件）。返済は 1,051.51・171.17・85.18・26.96・21.43・15.29・5.01・2.08・0.005 で合計 約 1,379 ドル | まねない（小さい。割引 5% として全部で数十ドル。liq_paper_aave がこの市場を見ている） |
| metis | 23,492,813 | 11,000 ブロック（残りは時間切れ） | Aave 型 0x65dec665ea1e96ee5203db321b5cd413b81b2bd2 に 3 件（liq_paper_aave が見ている市場） | まねない（少ない） |
| core | 41,037,026 | 24,000 ブロック | Compound v2 型（seBTC.B 0x92b609b6…・seUSDC 0x2f98cec4…、Comptroller 0xaba65b87…）に 8 件。1 者が 1 人の借り手を 127〜401 sat・1.6〜2.1 USDC ずつ | まねない（端数。protocols/llama-20261223-1840-names-never-seen と同じ結論） |
| pharos | 24,843,534 | 23,000 ブロック | 0 件 | 無し |
| ronin | 64,478,351 | 0（公開ノードが 403） | — | **未確認** |
| rsk | 9,468,687 | 0（公開ノードに eth_getLogs が無い） | — | **未確認**（Sovryn は別の単位が見ている） |
| bsc | 137,463,917 | 0（limit exceeded） | — | **未確認**（番地を絞らない読みは通らない。市場ごとに番地を絞って読む） |

## 学び
- Monad の公開ノードの 1 つ（gm.monad.at.htw.tech）は eth_blockNumber に 20 日ほど前の番号を返した。先頭は eth_getBlockByNumber("latest") の時刻と一緒に確かめる。
- 「同じ時刻のブロック」を先に探してから読むと、1 チェーン 3〜4 回の道具の呼び出しで済む。
