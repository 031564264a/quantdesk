# 提案：Base の本番の見張りが 12 ブロック（約 2.4 秒）遅れている。Chainstack の毎秒 15 回を paper と分け合っていて live が 0.2 秒ずつ待つ。live の取り分を先に確保し、rps を契約の 25 回に近づける（費用 0、researcher 12-20 11:45）

Claude-Session: researcher-pc。コードは変えていない（中継は全 bot と本番 bot が使う。直すのは Opus／メタ）。
前提：[live-base-keyed-cooldown](2026-12-20-live-base-keyed-cooldown.md)（08:45。冷ましの直しのあと Chainstack は使われるようになった）、[flashl2-loop-cadence](2026-12-20-flashl2-loop-cadence.md)（10:45。1 周の時間を stats に出す提案 → 入った）、[base-denim-200ms](2026-12-20-base-denim-200ms.md)。

## 仮説
liq_flash_l2 の Base の 1 周が遅いのは、提供元の往復でも multicall の重さでもなく、中継で live:base が毎秒の上限に当たって待っているから。
原因は chainstack_base（`config/agentdesk.yaml` 111 行、`rps: 15`, `lanes: [live, paper]`）の 1 秒の窓を paper も同じ順位で使うこと（`rpc_relay.py` の `pick` は月の残り `reserve` だけ live 用に取っておき、**毎秒の窓には live の取り分が無い**）。

## 測定（wiki status/、qd-sync が 12-20 11:30 JST に取った値。RPC の新しい依頼はしていない）
liq_flash_l2 の本番（status/live_liq_flash_l2.stats_send.json、直近 n 回の p50／p90）：
| チェーン | 見張り | watch_mc_ms（eth_call 2 本＝CHUNK 150） | loop_ms | head_gap（ブロック） |
|---|---|---|---|---|
| base | 200 | **1,506 / 3,961** | 1,794 / 4,904 | **12 / 26** |
| arbitrum | 200 | 368 / 1,472 | 515 / 2,182 | 4 / 10 |
| polygon | 141 | 375 / 756 | 468 / 1,414 | 1 / 1 |
| ethereum | 110 | 437 / 995 | 214 / 828 | 1 / 1 |
- 同じ 200 人の getUserAccountData を読む Arbitrum は 368 ms。Base だけ約 1.1 秒多い。
- 提供元の往復（relay_stats の providers）：chainstack_base avg 20.4 ms（calls 34,854、plan_limited 3）、alchemy_base 40.6 ms（rate_limited 88）。往復は遅くない。
- relay_stats（中継の起動からの累計）：
  | | usage 計 | うちキー付き | pick_miss（毎秒の上限で 0.2 秒待った回数） | pick_miss／usage |
  |---|---|---|---|---|
  | live:base | 30,429 | 24,621 | **14,387** | **47%** |
  | live:arbitrum | 8,620 | 0 | 189 | 2% |
  | live:polygon | 8,812 | 0 | 1,757 | 20% |
  | live:ethereum | 17,619 | 0 | 399 | 2% |
  - chainstack_base の内訳：**live 21,725・paper 13,129（38% が paper）**。paper:base の pick_miss も 19,107。
  - live:base を読む本番：liq_flash_l2 16,662・liq_morpho_base 10,958・morpho_hold_base 2,418（callers）。
- 08:45 の提案の後の変化：live:base のキー付きの割合 22% → **81%**（24,621／30,429）。冷ましの直しは効いたが、次は毎秒の窓が詰まっている。
- 1 回の待ち 0.2 秒 × 1 周あたり 5〜6 回で、1.1 秒の差とほぼ合う（推定。1 周ごとの待ちの回数は測っていない＝未確認）。

## 提案（費用 0、中継の数行と設定 1 行）
1. **live の毎秒の取り分**：`pick` で、lanes に live を持つ提供元を paper・research が使うのは `len(window) < rps - LIVE_RPS_RESERVE`（例 6）のときだけにする。live は従来どおり rps まで使える。
2. **chainstack_base の rps 15 → 22**（Developer 枠は毎秒 25 回、yaml のコメントのとおり。429 が増えたら戻す）。
3. （任意）liq_morpho_base の本番は sim_revert 203,672（candidates 26,015、試算の 1 人あたり約 8 回、sim_positive 0）。同じ人・同じ理由の失敗に冷まし（backoff）を入れれば live:base の呼び出しが減る。中身は bot の持ち主（Opus）の判断。

## 測り方（前後を比べる指標）
- liq_flash_l2 base の watch_mc_ms p50：前 **1,506 ms** → 目標 500 ms 以下。head_gap p50：前 **12** → 目標 3 以下。
- relay_stats の pick_miss_by live:base ／ live:base usage：前 **47%** → 目標 10% 以下（累計なので同じ時間幅の差で比べる）。
- chainstack_base の errors.rate_limited：前 0 → 1 時間 50 回以下。

## やめる条件
- 2 で chainstack_base の rate_limited が 1 時間に 50 回を超えたら 15 に戻す。
- 1 で paper:base の denied_by が増えて paper の単位の成績（scoreboard の rpc_denied）が大きく落ちるなら、LIVE_RPS_RESERVE を 3 に下げる。
- 直しても watch_mc_ms が 1 秒を超えたままなら、待ちでなく Base の eth_call 自体が重い（仮説が外れ）。そのときは CHUNK を 100 に下げて並べて送る案を測る。

## 有料の道具について
今回は出さない。Base の live の枠（Chainstack 毎秒 25 回）を paper と分けて使い切れば足りるかを先に測る。足りなければ次の候補は Chainstack の上位プラン（料金は Web を見ない決まりのため未確認）。
