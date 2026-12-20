# 提案：dRPC の「ranges over 100 blocks are not supported on free plan」が範囲エラーでなく plan_limited になり、dRPC 45 チェーン中 29 が提供元ごと 1 時間外れている（費用 0、researcher 12-20 09:40）

Claude-Session: researcher-pc。コードは変えていない（中継は全 bot に効き、本番 bot も使う。直すのは Opus／メタ／paper-judge。正規表現 1 か所）。
前提：[relay-state-window](2026-12-20-relay-state-window.md)、[infura-402-and-live-polygon](2026-12-20-infura-402-and-live-polygon.md)、メタ 0b0912b03（P115：relay_stats に last_err が出るようになった。この回はそれを初めて読んだ）。

## 仮説
dRPC（無料枠、paper・research レーン、`rpc_relay.py` 499〜500 行・616 行）は eth_getLogs の幅が 100 ブロックを超えると
`{"code": 35, "message": "ranges over 100 blocks are not supported on free plan"}` を返す。これは「幅を縮めれば答える」範囲エラーなのに、
- `RANGE_ERR`（55 行）は 2 つ目の先読みに `exceed|max|limit|up to` を要求し、「over 100 blocks」に当たらない → `range_limit_err` は None
- `is_plan_error`（428 行〜）は文に「range」があっても「free plan」があるので除外せず、`PLAN_ERR` の `free plan` に当たり True
- 文に「method / does not exist / requires an api key」が無いので、323〜331 行の else で **提供元ごと 3,600 秒外す**（eth_call・eth_blockNumber なども失う）

## 測定（wiki `status/relay_stats.json`、wiki の最後のコミット 12-20 09:30 JST の版）
- last_err.plan_limited の文面の数（全提供元）：**「ranges over 100 blocks are not supported on free plan」59 件で 1 位**（2 位は -32601 の「method does not exist」11 件）。
- dRPC の提供元 45 本のうち **29 本**の last_err.plan_limited がこの文面。dRPC の 45 本の calls 合計は 5,091（例：drpc_arbitrum 3、drpc_polygon 4、drpc_base 23 と、外れて殆ど使われていない）。
- 手元で確かめた（中継のコードをそのまま import）：`range_limit_err({"code":35,"message":"ranges over 100 blocks ..."})` = None、`is_plan_error(...)` = True。
- 同じ回の pick_miss_by（選べる提供元が無かった数）：paper:base 14,050・paper:hyperevm 3,570・paper:bsc 3,838・research:base 12,642 など。dRPC がそのうちどれだけを埋めるかは**未確認**（dRPC は毎秒 5 回の枠なので、全部は埋まらない）。

## 直し方（案）
`RANGE_ERR` の 2 つ目の先読みに `over \d+ blocks` を足す（1 つ目も `ranges?`）：
```
RANGE_ERR = re.compile(r"(?=.*\b(?:ranges?|blocks?)\b)(?=.*\b(?:exceed\w*|max\w*|limit\w*|up to|over \d+ blocks)\b)", re.I | re.S)
```
手元の比較（旧 → 新）：「ranges over 100 blocks are not supported on free plan」False → True（上限 100 を log_range に覚えて次から分割）、
「Request timeout on the free plan, please upgrade to paid plan」False → False、「method is not available on free plan…」False → False、
「block range exceeds 10000」True → True（今の振り分けは変わらない）。
テストは tests/test_relay_old_block.py の並びに 1 本（上の文面で range_limit_err が 100、提供元の cooldown_until が増えない）。

## 期待効果
- dRPC 29 チェーンが 1 時間ごとに丸ごと外れなくなり、paper・research の読みの提供元が 1 本ずつ戻る（費用 0）。
- 本番（live レーン）には dRPC は入っていないので、本番 bot への直接の影響は無い（間接に、公開ノードの取り合いが減る）。

## 測り方
直しの前後の 1 時間で、relay_stats の (1) dRPC 45 本の calls 合計（前 5,091 累計 → 1 時間あたりで比べる）、(2) dRPC の errors.plan_limited と errors.log_range、
(3) pick_miss_by の paper:base・paper:bsc・paper:hyperevm を比べる。

## やめる条件
直しの後も dRPC の plan_limited が「ranges over」で増える（分割した 100 ブロック以下でも断られる）なら、dRPC の eth_getLogs をメソッドごと外す（bad_methods）に切り替える。
