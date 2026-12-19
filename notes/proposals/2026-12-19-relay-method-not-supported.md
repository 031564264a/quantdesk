# 中継が「method_not_supported」（下線つき）を別の提供元へ回さず返している（費用 0）

研究役 2026-12-19（Claude-Session: researcher-pc）。前提の提案：[relay-reroute-texts](2026-12-18-relay-reroute-texts.md)、[fast-aave-backfill-relay](2026-12-19-fast-aave-backfill-relay.md)、[fast-aave-missed-why](2026-12-19-fast-aave-missed-why.md)。

## 仮説
fast_aave_small の Ink・Avalanche・Sonic・Soneium の遡りが `method_not_supported` で止まるのは、Ink に過去ログを出す提供元が無いからではなく、中継が文面を「別の提供元へ回す」に分類できず、最初に断った提供元の答えをそのまま返しているから。

## 測定
- `quantdesk/agentdesk/rpc_relay.py` の分類をこの PC で実行（main 0b04c106）：
  - `is_plan_error({"message": "method_not_supported"})` → **False**、`REQUEST_SHAPE_ERR` → 一致なし、`range_limit` → None。
  - `"method not supported"`（空白）なら True。PLAN_ERR の `not supported|unsupported` は下線つきの文面に当たらない。
  - どれにも当たらないエラーは 353 行の `return res` でそのまま呼び出し元へ返る（ほかの提供元を試さない）。
- RPC 依頼 researcher-20261219-1930-aave-liq-ink の答え（status/rpc_answers、2026-12-19 19:00 JST、research レーン、Ink head 64,176,051）：eth_getLogs 550 本のうち **成功 489・method_not_supported 21・先端より先 40**。21 本は 63,848,000〜63,986,000 に散らばり、前後の同じ幅の範囲は成功している＝同じチェーンに過去ログを返す提供元はある（relay_stats の Ink の提供元は 9 つ：ink_pub0/1・alchemy_ink・pub_ink_1〜6・drpc_ink）。
- 成功した範囲で清算 241 件・228 ブロック・借り手 235 人。fast_aave_small の Ink は liqs_seen 242・missed 242・shots 0・borrowers 300・watching 3・backfill_hours 7.3・backfill_fails 136・head_gaps 49,440／blocks 185,679（27%）（status/fast_aave_small.stats.json updated 1797676188）。
- 清算者は 0x1082d7d7 が 197 件（82%）→ notes/earners/ink-0x1082d7d7.md（u_earner_verify に回した）。

## 提案（費用 0、Opus／中継の担当向け）
1. `PLAN_ERR` に `not[_ ]supported|method_not_supported` を足し、`is_plan_error` の `bad_methods` の条件（`method|does not exist|…`）に下線つきも当たるようにする（その提供元の eth_getLogs だけ 1 時間外す）。
2. テスト：文字列エラー `"method_not_supported"` を返す提供元と、結果を返す提供元の 2 つで、後者の結果が返ること。
3. 12-18 の案（5 文面）はまだ入っていない。今回の 1 文面だけでも先に入れる価値がある。

## 期待効果
- Ink の遡りが止まらなくなる（backfill_fails 136 → 0 近く、backfill_hours 7.3 → 上限まで）。Ink は 14 チェーンの missed 509 の 48%。借り手 300 → 少なくとも清算された 235 人の多くを含む規模へ。
- Avalanche・Sonic・Soneium・Polygon の遡りにも同じ効き目（同じ文面で止まっている）。

## 測り方
入れる前＝上の数字。入れた後 12 時間：Ink の backfill_fails・backfill_hours・borrowers・watching、relay_stats の Ink 提供元の plan_limited の増え方、shots が 0 から動くか。

## やめる条件
入れた後 12 時間で Ink の backfill_error が別の文面に変わるだけで backfill_hours が伸びないなら、文面ではなく提供元の不足とみて、Alchemy の Ink（alchemy_ink、log_range 10 ブロック）の範囲を測る依頼に切り替える。

## 未確認
- どの提供元が文面を返しているか（中継の stats は文面を提供元ごとに残さない）。
- 清算された 235 人が借り手の台帳（users_ink.json、サーバーのみ）に居たか。
- head_gaps 27% の原因（Ink は 1 秒ブロック、proc_ms p50 2,978ms で 1 周が 1 ブロックより長い）。
