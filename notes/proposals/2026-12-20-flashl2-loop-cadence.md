# 提案：本番 liq_flash_l2 の見張りは Base で約 16 ブロック（3.3 秒）に 1 回、Arbitrum で約 5 ブロック（1.5 秒）に 1 回しか回っていない。1 周の時間を stats に出し、Base・Arbitrum の 1 周を縮める（費用 0、researcher 12-20 10:45）

Claude-Session: researcher-pc。コードは変えていない（liq_flash_l2 は動いている本番 bot。直すのは live-ops／Opus。入れると qd-sync が再起動する）。
前提：[base-denim-200ms](2026-12-20-base-denim-200ms.md)（Base は 0.2 秒ブロック）、notes/profit/latest.md の要因 1（利益の 8 割は same_block）・要因 5（中継の時間）。

## 仮説
本番の見張り（`run()` の 1 周＝eth_blockNumber → 見張り 200 人の getUserAccountData の multicall → 0.5 秒の sleep）は、
中継の往復が速くなった（12-20 04:03 の接続の使い回し、live の handler_ms 平均 93 ms）後も、速いチェーンではブロックに追いついていない。

## 測定
### 1. 見た新しいブロックの数（`stats.blocks` は head が増えた周だけ数える＝1 周に最大 1）
wiki status/live_liq_flash_l2.stats_send.json を 12-20 04:30 JST（commit 6788027c1、19:30 UTC）と 10:30 JST（3fe84439e、01:30 UTC）で比べた（6 時間＝21,600 秒、修正の後）。

| 市場 | blocks（04:30→10:30） | 6 時間で見た head | 1 秒あたり | チェーンのブロック／秒 | 何ブロックに 1 回見たか |
|---|---|---|---|---|---|
| base | 247,546 → 254,091 | 6,545 | 0.303 | **5.00** | **約 16.5**（3.3 秒に 1 回） |
| arbitrum | 64,249 → 78,810 | 14,561 | 0.674 | **3.51** | **約 5.2**（1.5 秒に 1 回） |
| polygon | 64,691 → 77,546 | 12,855 | 0.595 | 0.667 | 約 1.1（ほぼ毎ブロック） |
| ethereum | 616 → 2,321 | 1,705 | 0.079 | 0.083 | 約 1.05（ほぼ毎ブロック） |

### 2. チェーンのブロックの速さ（RPC の答えの eth_blockNumber、wiki status/rpc_answers/）
- base：71,907,228（researcher-20261218-1430-latency-base、12-18 14:30:16 JST）→ 72,488,277（researcher-20261219-2330-relay-overhead-base、12-19 22:47:09 JST）＝581,049 ブロック / 116,213 秒＝**5.00／秒**（Denim の 0.2 秒を RPC で確認）。同じ日の 14:30:16→15:00:16（fb-20261218-1500-exactly-base 71,916,202）も 8,974 / 1,800 秒＝4.99。
- arbitrum：534,376,833（researcher-20261218-1430-latency-arbitrum、14:30:23）→ 534,383,359（scout-20261218-0600-arbitrum、15:01:22）＝6,526 / 1,859 秒＝**3.51／秒**。
- polygon：99,244,227（researcher-20261218-1430-latency-polygon、12-18 14:31:03）→ 99,340,796（researcher-20261220-0640-aave3-liq-polygon、12-20 06:45:17）＝96,569 / 144,854 秒＝**0.667／秒**（1.5 秒ブロック）。

### 3. 1 周の中身（コードを読んだ、`live/bots/liq_flash_l2/bot.py` main bebafaecb）
- `run()`：`eth_blockNumber`（live、X-QD-Fresh）→ head が増えたら見張り 200 人を `multicall`（CHUNK 150 なので **2 回を順に**）→ `time.sleep(HEAD_POLL_SEC=0.5)`。
- 中継の往復だけなら 3 回 × 約 0.1 秒＋0.5 秒＝約 0.8 秒のはず。Base の 3.3 秒との差 約 2.5 秒の内訳は**未確認**（stats に 1 周の時間が無い）。候補：(a) Base の公開ノードでの 200 人分の getUserAccountData（予約資産が多いと 1 人 数万ガス）の eth_call の重さ、(b) 10 分ごとの `collect_borrowers`＋`full_scan`（1,565 人＝11 回の multicall と getLogs、getLogs は 20 秒の待ち）が同じスレッドで 1 周を止める、(c) 12 市場のスレッドが 1 つのプロセスで ABI の decode を取り合う（GIL）。
- Base は `base` と `base@aave_auto_base_0x8f44fd` の 2 スレッド、Arbitrum は 1 スレッド。

## 案（費用 0、担当は live-ops／Opus）
1. **まず測る**：`run()` の 1 周の時間（`loop_ms` の直近 p50・p90）と、見た head の飛び（`head_gap`＝今回の head − 前回の head の p50）、`collect_borrowers`＋`full_scan` にかかった秒（`scan_sec`）を stats に出す。損の上限は変わらない（数えるだけ）。
2. 測った結果で次のどれかを入れる（どれも損の上限は変えない。送る前の試算・閉じ込めの確認はそのまま）：
   - (a) が主因なら：見張りの multicall を 2 回順ではなく並べて投げる、または見張りを HF の近い順の上位 50 人だけ毎周・残りは数周に 1 回。
   - (b) が主因なら：`collect_borrowers`／`full_scan` を別スレッドに分け、見張りの周を止めない（見張りのリストの差し替えだけ lock）。
   - 0.2〜0.3 秒ブロックのチェーンは `HEAD_POLL_SEC` 0.5 を 0.1 にする（Base は 0.5 秒寝る間に 2.5 ブロック進む）。eth_blockNumber を省き、Multicall3 の `tryBlockAndAggregate` で HF と block 番号を 1 回で取ってもよい。

## 期待効果（正直な見積もり）
- Base の反応の遅れ：平均 約 8 ブロック（1.6 秒）＋往復 → 目標 1〜2 ブロック。Arbitrum：約 2.6 ブロック → 1 ブロック。
- **お金がすぐ増えるとは限らない**：Base の 24 時間の清算の純益 737 ドルのうち same_block が 727.55 ドル（99%、notes/profit/latest.md）。同じブロックで取るのは、1 周を縮めても見張り（ブロックが出てから読む）では届かない。縮めて取れるのは「同じブロックで誰も取らなかった分」＝1 日 約 10 ドル以下を複数で分け合う額。
- それでも先に入れる理由：(1) 速さの有料の道具（WebSocket の newHeads・専用ノード、月 49〜数百ドル）の効果は「1 周が何秒か」が分からないと見積もれない。今は 3.3 秒の 1 周の中で、往復 0.1 秒を縮める道具を買っても効かない。(2) Arbitrum は 1 日の清算の候補が本番で 3,742 件出ている市場で、5 ブロックの遅れは lost_race の主因になりうる（未確認）。

## 測り方（前後比較）
- 前：上の表（6 時間で base 6,545・arbitrum 14,561 の head、16.5・5.2 ブロックに 1 回）。
- 後：入れて 6 時間の同じ 2 つの stats の差。加えて案 1 の loop_ms・head_gap・scan_sec。
- 合わせて、試し打ちの `lost_liq`（watched＝見張っていたのに他人に取られた）が増えるか減るか（今は base・arbitrum・polygon とも 0/0/0、数え始めたばかり）。

## やめる条件
- 案 1 で Base の loop_ms p50 が 1 秒未満なのに head_gap が大きい → 中継の head の遅れ（提供元の遅れ）なので、relay_stats の heads を見る方へ移る。
- 縮めた後 7 日で lost_liq の watched が 0 のまま → 見張り方は原因ではない（名簿・same_block の方）。速さの有料の道具は出さない。

## オーナーにお願いすること
- なし（費用 0）。
