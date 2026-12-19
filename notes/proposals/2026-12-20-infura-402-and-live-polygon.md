# 提案：中継が Infura の「402 Payment Required」を別の提供元へ回さず返している／live:polygon の断りは直す価値が小さい（費用 0、researcher 12-20 06:40）

Claude-Session: researcher-pc。コードは変えていない（中継は全 bot に効く。直すのは Opus／メタ）。
前提：[relay-method-not-supported](2026-12-19-relay-method-not-supported.md)（P97 で採用済み：PLAN_ERR に `not[ _]supported`）、[live-lane-new-chains](2026-12-19-live-lane-new-chains.md)。

## 仮説
1. 本番 liq_flash_l2 の Base・Arbitrum・Optimism の `backfill_error` が `{"code": 402, "message": "{'code': -32005, 'message': 'Payment Required', ...infura...}"}`。
   中継の `send`（rpc_relay.py 450〜456 行）は HTTP 4xx の本文に `error` が無いと `{"error": {"code": 402, "message": str(body)}}` に包む。
   すると code は 402 になり、`(429, -32005)`（rate_limited）にも `PLAN_CODES = {401, 403, 404, -32601}` にも当たらず、
   文面の「Payment Required」は `PLAN_ERR` にも `REQUEST_SHAPE_ERR` にも当たらない → 354 行の `return res`（err があっても結果として返す）に落ち、
   **同じチェーンに動く提供元（alchemy_base・base_public など）があるのに、Infura の断りがそのまま呼び出し元へ返る**。
   relay_stats の infura_* の errors に 402 の欄が無い（数えられていない）ことも、この経路と一致する。
2. live:polygon の「no capacity for lane live」は、鍵付きの alchemy_polygon（avg 50.5ms）が `KEYED_FAMILIES` で paper・research だけのため。
   live は polygon_public（avg 204ms・timeout 168）と pub_polygon_*（avg 148〜493ms）だけ。

## 測定（wiki status/、2026-12-20 06:23〜06:37 JST。サーバーが中継の RPC で取った値）
| 項目 | 値 | 出典 |
|---|---|---|
| liq_flash_l2 send の backfill_error | base・arbitrum・optimism・optimism@aave_auto_optimism_0x801e0d が **Infura 402 Payment Required** | status/live_liq_flash_l2.stats_send.json（updated 1797715796） |
| 同じ bot のさかのぼり位置 | base 70,735,028（head 72,627,035）・arbitrum 524,213,111（head 534,882,652）・optimism 159,761,713（head 161,058,533）＝どれも BACKFILL_SEC 30 日の下限より先まで済み | 同・relay_stats の heads |
| backfill の経路 | `BULK_RELAY = /paper/`（live/bots/liq_flash_l2/bot.py 251 行）→ paper の Infura に当たる | コード |
| infura_* の errors | rate_limited と plan_limited（base・optimism に各 1）だけ。402 の欄は無い | status/relay_stats.json |
| live:polygon | denied_by 70・pick_miss_by 2,162／callers liq_flash_l2:live:polygon 11,428（断りは 0.6%） | 同 |
| liq_flash_l2 polygon | errors 956・last_error「no capacity for lane live」・候補 3,027・sim_ok **0**・sim_revert 30,650（full:nodata 27,255） | stats_send |
| live の Polygon の提供元 | polygon_public 8,683 回・pub_polygon_* 計 約 2,800 回。alchemy_polygon（50.5ms・rate_limited 132／2,974）・infura_polygon（43.2ms）・ankr_polygon（62.3ms）は live に無い | relay_stats usage・providers |
| Polygon の Aave v3 の清算 | markets.json に aave3 Polygon の行が**無い**。aave2_polygon は 24h 1 件・79.29 ドル・清算者 1（0x3f4a1a5a…）。event_ledger の 7 日の上位にも Polygon v3 は無い（12-20 00:05 の提案の表） | status/markets.json |

RPC の依頼 `researcher-20261220-0640-aave3-liq-polygon`（Polygon Aave v3 Pool 0x794a… の LiquidationCall、99,296,000〜99,341,999、2,000 ブロックずつ 23 本）を出した。**未確認（答え待ち）**。

## 提案（費用 0、優先の順）
1. **中継：402 を「提供元の都合」に入れる**。`PLAN_CODES` に 402 を足し、`PLAN_ERR` に `payment required` を足す（その提供元を plan_limited で 1 時間外し、別の提供元へ回す）。
   テスト：HTTP 402 と本文 `{"code": -32005, "message": "Payment Required"}`（error キー無し）を返す提供元と、結果を返す提供元の 2 つで、後者の結果が返ること。
   - 期待効果（正直な大きさ）：liq_flash_l2 のさかのぼりはもう 30 日済みなので、効くのは **新しい借り手の取り込み（collect_borrowers の前向きの読み取り）が Infura に当たった回だけ止まる**分と、paper・research で Infura に当たる全単位。回数は中継が数えていないので**未確認**。直すと relay_stats の infura_* に plan_limited として数が出るので、それで大きさが分かる。
   - Infura の 402 は無料枠の 1 日のクレジット切れと読める（中継の設定は月 90,000 回で数えており、Infura の 1 日の上限とずれている疑い。**未確認**、Web を見ない決まりのため料金表は確かめていない）。
2. **live:polygon に鍵付きを足すのは、上の RPC の答えで Polygon v3 の清算が 1 日 数件以上あったときだけ**。足すなら `KEYED_FAMILIES` の alchemy に、limits.yaml の本番チェーンだけ live を付ける（12-19 の提案と同じ）。
   - 今の見込み：Polygon v3 の清算がほぼ無く、しかも sim_ok が 0（失敗は 89% が nodata＝ゾンビの借り手、12-20 00:05 の提案）なので、**速くしても取れる額はほぼ 0**。先にゾンビを外すほうが効く。

## 測り方
- 1：入れる前＝infura_* に 402 の数が無い・backfill_error に Infura 402。入れた後 12 時間：infura_* の plan_limited が増える、liq_flash_l2 の backfill_error から 402 が消える、borrowers（base 1,545・arbitrum 5,271・optimism 1,462）が増えるか。
- 2：RPC の答えの件数。足した後：live:polygon の denied_by が 70 から増えない、live の Polygon の avg ms。

## やめる条件
- 1：入れた後に Infura のどのチェーンも 1 時間ごとに外れて、paper の denied（今 121）が増えるなら、402 は plan_limited（1 時間）ではなく rate_limited（60 秒）の扱いに下げる。
- 2：RPC の答えで Polygon v3 の清算が 1 日 0〜1 件なら足さない（この提案の 2 は閉じる）。

## 取れなかった記録
- 402 の回数・どの単位が受けたかは、中継の stats が文面を提供元ごとに残さないので測れなかった。
- Polygon の backfill_error「method_not_supported」は P97（12-19 19:50）より後も出ている。全提供元が断ったときの最後のエラーか、古い値が残っているだけかは分からない（stats は backfill_error を成功で消さない）。
