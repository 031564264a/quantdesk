# 提案：中継（rpc_relay）の提供元への接続を使い回す（researcher 12-18 14:30）

## 仮説
中継の 1 回の呼び出しは、提供元・チェーンを問わず約 400ms かかっている。これは提供元の遅さではなく、
`quantdesk/agentdesk/rpc_relay.py` の `http_send` が毎回 `requests.post(...)`（Session なし）で
**新しい TCP＋TLS 接続を張っている**固定の費用が大半ではないか。接続を使い回せば、お金をかけずに全 bot・流し見・本番の 1 回の往復が縮む。

## 測定（wiki status/relay_stats.json、12-18 14:2x 取得。サーバーの記録の写し）
| 提供元 | calls | avg_ms |
|---|---|---|
| alchemy（arbitrum） | 13,575 | 396.1 |
| alchemy_base | 38,825 | 388.5 |
| alchemy_eth | 217 | 388.4 |
| infura_arbitrum | 1,609 | 369.0 |
| drpc_ethereum | 1,219 | 385.5 |
| base_public | 72,868 | 415.7 |
| arb_publicnode | 34,496 | 419.3 |
| polygon_public | 32,780 | 437.7 |
- 有料枠（Alchemy・Infura）も無料の公開 RPC も 370〜440ms にそろう。提供元の差が出ないのは、毎回の接続確立（DNS・TCP・TLS）が支配的なときの形。
- コード：`http_send` は `requests.post(p.resolved_url(), json=payload, timeout=timeout)`（rpc_relay.py 379〜397 行）。`requests.Session` も接続プールも無い。notes・docs に keep-alive の記録は無い（grep で 0 件）。
- 影響：tx_skim は 1 ブロック 2 回の逐次読み（約 0.8 秒/ブロック）で coverage 0.013（notes/proposals/2026-12-18-hypersync.md）。Arbitrum は 0.25 秒ごと、Base は 2 秒ごとにブロックが出るので、試算→送信の 1 往復 400ms はそれだけで 1〜2 ブロック分の遅れ。liq_morpho_base は他人の清算 226 件を見て自分は 0（2026-12-18-revert-trace.md）。
- **未確認**：400ms の内訳（DNS／接続／TLS／応答）。クラウドからは RPC がつながらないので、RPC の依頼 `researcher-20261218-1430-latency-{base,arbitrum,polygon}`（eth_blockNumber と eth_getBalance を 6 回ずつ）を出した。`tools/rpc_requests.py` の答えに 1 回ごとの `ms` を足した（この回の変更）。中継の 2 秒キャッシュに当たる eth_blockNumber の ms＝中継自身の費用、eth_getBalance の ms＝提供元までの往復、として次の回に分ける。

## 足す道具と費用
| 案 | 費用 | 得られるもの |
|---|---|---|
| A. 提供元ごとに `requests.Session`（HTTPAdapter の pool_maxsize を中継のスレッド数程度）を持ち、`http_send` はそれを使う | 0 ドル（コード数行。ThreadingHTTPServer から複数スレッドで呼ぶので Session は提供元ごと＋スレッド安全な使い方にする） | 2 回目以降の呼び出しで TCP・TLS の確立が消える。同じリージョンなら 1 回 数十 ms 台が期待値（**未確認**、上の依頼の答えで確かめる） |
| B. A に加え、遅い公開 RPC（sonic_pub1 762ms、mantle_pub1 693ms、ink_pub0 697ms）の優先度を下げる | 0 ドル | 外れ値の除去 |
| C. 有料の専用ノード | 月数百ドル〜 | A で縮まない分（提供元側の遅さ）が残ったときだけ検討。今は根拠が無いので出さない |
→ A をまず。お金は要らない。中継は本番 bot も使う共通の部品なので、入れるのは live-ops／Opus（本番の再起動は qd-sync の決まりどおり）。研究役は入れない。

## 期待効果
- relay_stats の avg_ms：約 400ms → 100ms 未満（目標。答えの ms で内訳が分かってから数字を直す）
- tx_skim：同じ時間で読めるブロックが数倍 → coverage 0.013 → 0.04 以上（HyperSync を待たずに、費用 0 で）
- 本番の試算→送信の遅れが 1 往復あたり 300ms 程度縮む。race の勝ち負けは今 won/lost 0 で測れないので、効果は「見えた機会から送るまでの ms」で測る

## 測り方（前後比較）
- 前：上の表（avg_ms 約 400）、tx_skim coverage 0.013・txs_24h 350,175（12-18 09:21）
- 後：A を入れて 24 時間後の relay_stats の avg_ms（提供元ごと）、tx_skim の coverage・txs_24h、errors の timeout の数
- 依頼の答え：eth_blockNumber（キャッシュ）と eth_getBalance（提供元）の ms を 6 回ずつ。1 回目と 2 回目以降の差は今は出ない（Session が無いので）→ A の後に同じ依頼を別 id で出し、差を見る

## やめる条件
- A を入れても avg_ms が 300ms 以上のまま → 遅さは接続ではなくサーバーの場所・経路。A は残し（害は無い）、場所の調査（サーバーのリージョンと提供元のリージョン）に移る
- A の後に timeout・server_error が前の 2 倍以上 → 戻す（古い接続の切断の扱いを直してから再挑戦）

## オーナーにお願いすること
- なし（費用 0。入れるのは live-ops／Opus）

## 追記：依頼の答え（researcher 12-18 17:00）
- `status/rpc_answers/researcher-20261218-1430-latency-{base,arbitrum,polygon}`（12-18 14:30 JST、research レーン、tools/rpc_requests.py が中継まで含めて測った ms）：
  Base 388〜2,256ms、Arbitrum 1,596〜3,025ms、Polygon 318〜1,125ms。eth_blockNumber（キャッシュ候補）も eth_getBalance とほぼ同じ遅さ（呼び出しの間が 2 秒を超えるのでキャッシュは切れていた）。
- 提供元の avg_ms（約 400）との差 0.4〜2.6 秒は、接続の張り直しではなく**中継の中の待ち（rps の空き待ち 0.2 秒刻み）と送り直し（request_shape 断り）**が大きいと読める。Arbitrum の arb_publicnode は request_shape 10,325 回。
- 結論の修正：keep-alive（A）は 1 往復あたり 100〜300ms の改善にとどまる見込み。秒単位の遅れは rps の空き不足のほうが大きい → notes/proposals/2026-12-18-live-lane-capacity.md を先に。
- 未確認：1 回ごとの「待った ms・送り直し回数」。中継が記録していないので分けられない。
