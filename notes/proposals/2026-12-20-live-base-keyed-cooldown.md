# 提案：live:base でオーナーが登録した Chainstack（毎秒 15 回）がほぼ使われていない。1 回の plan_limited で提供元ごと 1 時間外す・429 1 回で 60 秒外す冷まし方を、キー付きの live 用は短くする（費用 0、researcher 12-20 08:45）

Claude-Session: researcher-pc。コードは変えていない（中継は全 bot に効き、本番 bot も使う。直すのは Opus／メタ／paper-judge）。
前提：[base-denim-200ms](2026-12-20-base-denim-200ms.md)（Base は 0.2 秒ブロック）、[relay-overhead](2026-12-19-relay-overhead.md)、[infura-402-and-live-polygon](2026-12-20-infura-402-and-live-polygon.md)。

## 仮説
live:base の本番 bot（liq_flash_l2・liq_morpho_base・morpho_hold_base）は、キー付きの速い提供元（往復 34〜52 ms）でなく、
公開ノード pub_base_*（往復 93〜315 ms）で多く読んでいる。原因は速さの道具が足りないことではなく、中継の冷まし方：
- `report_error`（rpc_relay.py 200〜202 行）と `COOLDOWN`（19 行）：`rate_limited` 1 回で 60 秒、`plan_limited` 1 回で **3,600 秒、提供元ごと**外す（323〜325 行。文面に method 等が無いとき）。
- 毎秒の上限だけで外れると `pick` が None → 0.2 秒待つたびに `pick_miss_by` が 1 増える（179 行・267〜282 行）。

## 測定（wiki status/relay_stats.json、qd-sync が 12-20 08:30 JST に中継から取った値。中継の起動からの累計）
| 提供元 | lanes | 設定の rps | calls | errors | 往復 avg_ms | heads.base |
|---|---|---|---|---|---|---|
| alchemy_base（キー付き） | live, paper | 5 | 1,562 | rate_limited 28・log_range 1 | 34.4 | 72,663,034 |
| chainstack_base（キー付き、Developer 枠 毎秒 25 回・月 300 万） | live, paper | 15 | **105** | **plan_limited 1** | 52.0 | **72,654,413** |
| drpc_base | paper, research | 5 | 143 | rate_limited 17・plan_limited 1 | 38.9 | 72,657,526 |
| base_public（最新の参考） | paper, research | 10 | 14,303 | request_shape 33 | 42.5 | 72,663,326 |
| pub_base_5 / 2 / 8 / 7 / 6 / 4 | live 含む | 各 4 | 5,861 / 1,573 / 1,679 / 1,370 / 1,105 / 403 | pub_base_2 timeout 464、pub_base_4 server_error 101 | 145 / 202 / 289 / 118 / 93 / 304 | — |

- usage の live:base：alchemy_base 1,099・**chainstack_base 102**・pub_base_* 合計 4,280（pub_base_5 2,665・2 417・8 401・7 362・6 278・4 114・0 23・9 20）。
  → **live:base の約 78%（4,280／5,481）が公開ノード**。キー付きのうち枠の大きい Chainstack は 2%。
- chainstack_base の heads は base_public より **8,913 ブロック古い**（0.2 秒ブロックで約 30 分）。heads は eth_blockNumber を答えたときだけ更新されるので、約 30 分以上使われていない＝plan_limited の 1 時間の冷ましの最中と合う（drpc_base も 5,800 ブロック＝約 19 分古い）。
- pick_miss_by：live:base 11,703（live の中で最多。live:polygon 897・live:arbitrum 589）。毎秒の上限での待ち（0.2 秒ずつ）を数えている。
- handler_ms（中継の中の時間）：live 平均 193.1 ms・2 秒超 440 回（n 33,013）。提供元の往復（34〜52 ms）との差の一部は、この待ちと遅い公開ノード。
- Base の本番 liq_flash_l2 は試算 0（candidates 0。status/live_liq_flash_l2.stats_dryrun.json）なので、**今この遅さで失った清算は確認できていない**（取れない主因は見張りの条件＝flashl2-debt-cap-zombies・block_sec）。liq_morpho_base は Base で速さの勝負をしている本番 bot なので効く。
- chainstack の plan_limited の文面は relay_stats に残っていないため**未確認**（無料の Developer 枠で使えないメソッド＝debug_traceCall・eth_simulateV1 などの可能性。文面に "method" が入っていれば bad_methods だけで済むはずなので、入っていない文面）。

## 提案（費用 0、中継の数行）
1. `report_error` / plan_limited の冷ましで、**最後のエラーの文面を提供元ごとに relay_stats に出す**（`last_err: {kind, code, message[:160], method, at}`）。まず原因の文面を見る。
2. plan_limited で提供元ごと外すのは **live を持つキー付きの提供元では、そのメソッドだけ外す**（`bad_methods[method]`）に変える。キー付きは「アカウントの枠切れ（402 等）」のときだけ提供元ごと外す。
3. `rate_limited` の冷ましを、キー付きで live を持つ提供元は 60 秒 → 5 秒程度に（毎秒の窓は `rps_ok` が既に守っている。429 は 1 秒の窓の端のずれで起きやすい）。
4. （任意）chainstack_base の `rps: 15` は、契約の毎秒 25 回の 6 割。冷ましを直したあと、429 が増えなければそのまま。

## 測り方（前後を比べる指標）
- relay_stats の usage で live:base のうちキー付き（alchemy_base＋chainstack_base）の割合：前 **22%**（1,201／5,481）→ 目標 70% 以上。
- pick_miss_by の live:base（中継の起動からの累計なので、1 時間あたりに直して比べる）、handler_ms の live の avg_ms（前 193.1）と over_2s（前 440）。
- chainstack_base の heads.base が base_public から 50 ブロック以内に保たれること。

## やめる条件
- 1 の文面が「アカウントの枠切れ」（月の上限・支払い）なら 2 は入れない（提供元ごと外すのが正しい）。そのときは Chainstack の月の使用量を確かめる（オーナーのダッシュボード）。
- 3 を入れて alchemy_base・chainstack_base の rate_limited が 1 時間に 100 回を超えるなら 60 秒に戻す。

## 有料の道具について
有料 RPC（専用ノード・上位プラン）は今回は出さない。live:base の遅さの原因は枠の不足でなく、持っている枠（Chainstack 毎秒 25 回）を冷ましで使えていないこと。上の費用 0 の直しで足りるかを先に測る。
