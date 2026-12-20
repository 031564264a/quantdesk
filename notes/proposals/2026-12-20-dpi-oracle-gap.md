# 研究 12-20 15:45：Polygon の DPI は Aave の値段 102 ドルに対し DEX で売ると 1 枚 11〜14 ドル。どの量でも清算は赤字なので HOP_FEES に 10000 は足さない（前の回の提案 2 を取り下げ）

Claude-Session: researcher-pc。コードは変えていない。前の回：[flashl2-hop-fee-10000](2026-12-20-flashl2-hop-fee-10000.md)、その前：[flashl2-unroutable-zombies](2026-12-20-flashl2-unroutable-zombies.md)。

## 仮説
DPI→WPOL(10000)→USDT の 2 段なら、借り手 0x3360b113 の清算でもらう 6〜7 DPI を借入 603.73 ドル＋ガス代より高く売れる。

## 測定（RPC 依頼 `researcher-20261220-1445-dpi-hop-polygon`、wiki status/rpc_answers/、2026-12-20 14:45:08 JST 回答、research レーン、eth_call・latest）
| 呼び出し | 結果 |
|---|---|
| Pool.getConfiguration(DPI 0x8595…a369) | LTV 0・**LT 5 bps**・**清算ボーナス 10%（11000）**・active 1・**frozen 1**・paused 0（清算はできる） |
| Oracle.getAssetPrice(WPOL / USDT) | 0.05929 / 0.99927 ドル |
| Pool.getUserAccountData(0x3360b113…) | 担保 8,194.46 ドル・借入 603.72 ドル・HF 0.00679 |
| QuoterV2.quoteExactInput DPI→WPOL(10000)→USDT(500) | 1 DPI → **14.23** USDT／3 → 38.91／6 → 68.73／7 → **77.30** |
| 同 →USDT(3000)／→USDC(500) | 7 DPI → 76.21／77.20（ほぼ同じ） |

計算：借入を全部返すと、もらう DPI = 603.72×1.10／102.00 ≒ **6.51 DPI**、売ると約 **72 USDT**。差し引き **約 −530 ドル**。
量を減らしても、DPI 1 枚あたり「返す借入 92.7 ドル（=102/1.1）」に対し「売って 14.2 ドル以下」なので **1 枚ごとに約 −78 ドル**。どの量でも赤字。

## 結論
- Aave の DPI の値段（102 ドル）と DEX の値段（1 枚 11〜14 ドル）が 7〜9 倍ずれている。DPI は凍結・LT 5 bps で Aave が手じまい中の資産。誰も清算しないのは速さではなく採算。
- **HOP_FEES に (10000,500)・(10000,3000) は足さない**（前の回の「やめる条件」に当たった）。前の前の回の提案 1（売れない担保の借り手を再起動をまたいで外す。費用 0）だけで足りる。
- 閉じ込めの守りの観点でも、このずれのある担保は手元に残すと値段が 1/7 になる。外すのが正しい。
- これは他人の値段のずれを突く話ではなく「取らない」判断。

## ついでに：24 時間の取り逃し（status/runner.scoreboard.json の board.u_liq_missed.latest.summary_24h、15:30 JST 頃）
| 市場 | 件数 | 純益（正） | 遅くても取れた | 速さ |
|---|---|---|---|---|
| aave_auto_bsc_0xe29a55 | 3 | 18,711（見込み） | 2,429.75 | 実際に残った額は約 1 ドル（slow_unrealized 16,281。notes/profit/2026-12-20-1340.md で既に分けた） |
| aave_ethereum | 1 | 27.08 | 0 | same_block |
| comp2_arbitrum_0xd9e6c3 | 4 | 25.26 | 0 | same_block 3 |
| aave_ink | 1 | 22.51 | 0 | same_block |
| aave_auto_linea_0xc6ff96 | 16 | 17.36 | 17.36 | >300s 3 |
| aave_auto_mantle_0xcfa5ae | 235 | 13.67 | 9.47 | same_block 10 |
| morpho_base | 8 | 10.49 | 0 | same_block 6 |
- BSC の見込みを除くと、24 時間で観測した清算の純益は全市場で約 **125 ドル**、そのうち遅くても取れたのは約 **32 ドル**（linea 17・mantle 9・arbitrum morpho 3・base comp2 2）。
- 残りは same_block（同じブロックで取られている）。有料 RPC・専用ノードで足せるのは「同じブロックに入る」部分だけで、上限は 1 日 100 ドル程度。月 50〜500 ドルの有料の道具は、今の市場の量では元が取れない見込み（前の回までと同じ判断）。

## 本番 liq_flash_l2 の状態（status/live_liq_flash_l2.stats_send.json、updated 1797748191 = 15:29:51 JST）
- base 見張り watch_mc_ms p50 344・p90 917 ms・head_gap p50 3（前の回 116／488・2 より少し悪化。14:16 JST 頃に中継が全チェーンで接続断＝last_error「Failed to establish a new connection」、f537e4b0b の中継の入れ替えと時刻が合う。一時的とみて次の回にもう一度測る）。
- polygon・arbitrum sim_ok 0 のまま（売れない担保の試算の繰り返し。上の結論どおり外す提案が残っている）。

## 有料の道具
出さない。理由は上の表（取れていない額の大半が same_block、遅くても取れる額は 1 日 30 ドル程度）。

## 次に測ること
- 次の回：base の watch_mc_ms が 15:30 の 344 ms から 200 ms 未満に戻るか（中継の再起動の影響かどうか）。
