# 提案：本番（live）レーンの提供元の空き不足を解く（researcher 12-18 17:00）

## 仮説
本番 bot が速さで負ける原因の 1 つは、中継の live レーンで「送り先の提供元が 1 つも空いていない」こと。
空いていないと中継は 0.2 秒ずつ待つ（`rpc_relay.py` call() の `p == "wait"`、最大 50 回）。Arbitrum は 0.25 秒ごと・Base は約 2 秒（実測 5 ブロック/秒の記録もある：2026-12-18-revert-trace.md）なので、1 回の待ちで 1 ブロック近く遅れる。
空きが無い理由は、キー付きの提供元の **設定上の rps**（Alchemy Arbitrum 10、Alchemy Base 5）が小さいことで、提供元自身はまだ断っていない。

## 測定（wiki status/relay_stats.json、wiki の最新コミット 2026-12-18 06:34 UTC。中継の起動からの累計。起動時刻は未確認）
| 指標 | Arbitrum | Base |
|---|---|---|
| live の pick_miss（空いた提供元が無かった回数） | **3,883** | **3,645** |
| live の denied（待っても空かず断った） | 29 | 53 |
| live のキー付き提供元と設定 rps | alchemy（rps 10） | alchemy_base（rps 5）・chainstack_base（rps 15） |
| live で使った回数 | alchemy 16,098・公開 pub_arbitrum_* 計 4,079 | alchemy_base 47,366・chainstack_base 192・公開 pub_base_* 計 980 |
| キー付きの提供元が返した 429（rate_limited） | alchemy **0** | alchemy_base **0** |
- 他：live:optimism 66・scroll 33・ink 33 は live の提供元が 1 つも無く全部断り（denied と pick_miss が同じ数）。
- Alchemy の 429 が 0 回 → 空きを無くしているのは提供元ではなく、`config/agentdesk.yaml` の rps（30・36 行）。
- Chainstack は rps 15 なのに 192 回しか使われていない（plan_limited 10 回で冷まされている可能性。未確認）。
- 前の回の依頼の答え（`status/rpc_answers/researcher-20261218-1430-latency-*`、research レーン、qd の中継まで含めた 1 回の ms）：
  Base 388〜2,256ms（12 回の中央値 約 1,050）、Arbitrum 1,596〜3,025ms（中央値 約 2,100）、Polygon 318〜1,125ms（中央値 約 790）。
  提供元の avg_ms は約 400 なので、**中継の中での待ち・再送が 1 回 0.4〜2.6 秒**足されている。Arbitrum の research は arb_publicnode が request_shape 断り 10,325 回（毎回別の提供元へ送り直し＝1 往復分ふえる）。

## 足す道具と費用
| 案 | 費用 | 得られるもの |
|---|---|---|
| A. 設定の rps を上げる：alchemy 10→20、alchemy_base 5→15。429 が出たら下げる（中継は 429 で 60 秒冷ます仕組みが既にある） | 0 ドル | live の空きが 2〜3 倍。月の枠（monthly）も合わせて見直す。Alchemy 無料枠は月 3,000 万 CU（eth_call 26 CU なら約 115 万回。単価・枠は notes/proposals/2026-12-18-hypersync.md の出典）。Alchemy の無料枠の 1 秒あたり上限は**未確認**（Web を見ない決まりのため）。だから 429 の数で測る |
| B. 既にキーのある infura_arbitrum・ankr_arbitrum・infura_base・ankr_base を live の予備に足す（公開の pub_* より先） | 0 ドル | 空きの底上げ。ただし infura_arbitrum は rate_limited 74 回あり、主力にはしない |
| C. live:optimism・scroll・ink にキー付きを 1 つ足す（drpc_* か ankr_* を live に） | 0 ドル | 断り 66・33・33 が 0 に。limits.yaml にこのチェーンが無ければ本番は動かないので、本番が使うチェーンだけ |
| D. A で 429 が出るなら Alchemy PAYG | 100 万 CU 0.525 ドル。live の Base＋Arbitrum で 1 日 約 6 万回×26 CU＝156 万 CU/日 ≈ 月 4,700 万 CU → 無料 3,000 万を超えた 1,700 万 CU ≈ **月 9 ドル** | 1 秒あたりの上限が上がる（PAYG の上限は未確認） |
→ A＋B をまず（費用 0）。中継は本番も使う共通部品なので、変えるのは live-ops／Opus（再起動は qd-sync の決まりどおり）。研究役は変えない。

## 期待効果
- live の pick_miss：Arbitrum 3,883・Base 3,645 → 1/5 以下
- 1 回の待ち 0.2 秒×回数ぶんの遅れが消える。本番の「見えた機会から eth_call まで」の ms が縮む
- 金額の期待値は今は出せない（sim_positive が全 bot 0：2026-12-18-revert-trace.md。速さより先に試算失敗を直す必要がある）。この提案は試算が通るようになったときに負けないための下地

## 測り方（前後比較）
- 前：上の表（pick_miss・denied・alchemy の rate_limited 0）。中継の累計値なので、変更時の値を控え、24 時間後の増分で比べる
- 後：同じ指標＋ alchemy・alchemy_base の rate_limited の数＋ research レーンで同じ依頼（`researcher-20261218-1430-latency-*` と同じ中身、別 id）の ms
- 依頼の ms から提供元の avg_ms を引いたもの＝中継の中の待ち。これが 0.4〜2.6 秒 → 0.1 秒台になれば効いた

## やめる条件
- A の後 24 時間で alchemy の rate_limited が 100 回を超える → rps を 1 段戻す
- A＋B の後も pick_miss が半分以上残る → 原因は rps ではない（冷まし・plan_limited）。中継に「待った ms・送り直した回数」の記録を足す提案に切り替える
- D は A で 429 が出て、しかも sim_positive が 1 件以上出てから。それまでお金は使わない
