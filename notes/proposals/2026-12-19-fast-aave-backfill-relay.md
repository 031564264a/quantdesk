# 提案：fast_aave_small の借り手の遡りが 7 チェーンで止まっている。12-18 の中継の文面の提案を入れ、2 文面を足す（費用 0、researcher 12-19 15:20）

Claude-Session: researcher-pc。コードは変えていない（中継は live レーンも通るので入れるのは live-ops／Opus。fast_aave_small は動いている paper の単位）。
前の提案 [2026-12-19-fast-aave-missed-why](2026-12-19-fast-aave-missed-why.md) の仮説 A（見張りの外）を数字で裏付けるもの。

## 測定（wiki status/fast_aave_small.stats.json、updated 1797668985 ＝ 12-19 15:09 JST 頃）
借り手の台帳は 742 時間（約 31 日）遡る設計（BACKFILL_SEC）。遡れたのは：

| チェーン | backfill_hours | backfill_fails | 借り手 | missed | 最後の遡りのエラー |
|---|---|---|---|---|---|
| ink | 31.4 | 125 | 301 | **242** | method_not_supported |
| arbitrum | 13.1 | 5 | 7,445 | 39 | logs_range_too_large（blockvectra） |
| polygon | 2.9 | 126 | 150 | 33 | Historical queries outside the latest 128 blocks require an API key（thymelabs） |
| avalanche | 3.3 | 123 | 78 | 9 | method_not_supported |
| bsc | 39.9 | 141 | 104 | 8 | only the latest 250 blocks are served |
| sonic | 1.4 | 112 | 3 | 0 | method_not_supported |
| soneium | 0.7 | 64 | 0 | 1 | method_not_supported |
| 比べ：base・optimism・gnosis・scroll・celo・mantle | 722〜742 | 1〜8 | — | — | 接続断（一時的） |

- **遡りが止まった 7 チェーンで missed 332 件（全 509 件の 65%）。** Ink だけで 242 件（48%）。
- bot.py 280 行：遡りが失敗すると `self.back = self.fwd`（古い区間をあきらめ、今から集め直す）。だから中継が同じエラーを返し続ける限り台帳は伸びない。
- この clone で `quantdesk/agentdesk/rpc_relay.py` の `PLAN_ERR`・`REQUEST_SHAPE_ERR`・`range_limit` に上の 5 文面を当てた（15:15 JST）：**5 件とも当たらない**（False・False・None）。当たらないエラーは別の提供元へ回されず bot へ返る。
  - 128 blocks・method_not_supported は 12-18 の提案 [relay-reroute-texts](2026-12-18-relay-reroute-texts.md) に既に書いたもの。**まだ入っていない**。
  - 新しく見つけた 2 文面：`only the latest \d+ blocks are served`（BSC）、`logs_range_too_large`（blockvectra、Arbitrum。数字が無いので range_limit が上限を読めない）。

## 案（費用 0）
1. 12-18 の提案の 1〜3 をそのまま入れる。
2. REQUEST_SHAPE_ERR に `latest \d+ blocks|logs_range_too_large` を足す（その要求だけ別の提供元へ）。`logs_range_too_large` は上限の数字が無いので、別の提供元へ回すか、中継が 1,000 ブロックに分ける。
3. （作り手／Opus へ）fast_aave_small の遡りの失敗で `self.back = self.fwd` にする前に、log_chunk を半分にして 1 回やり直す。

## 期待効果（正直な大きさ）
- 7 チェーンの台帳が 31 日分になる（今 0.7〜40 時間）。Ink の借り手は 301 人のまま清算 242 件を見逃しているので、増え方が一番大きい見込み。
- それで shot（HF<1 を見る）が出るかは別。前の提案の仮説 B（同じブロックで取られる）なら台帳が増えても shot は 0 のまま。お金は増えない（paper の観測が増えるだけ）。

## 測り方
- 入れる前（上の表）：7 チェーンの backfill_hours・borrowers・missed・shots。
- 入れた後 12 時間：backfill_hours が 100 時間を超えたチェーンの数、borrowers の増え方、shots が 0 から動いたか。missed のうち shot 済みの割合。

## やめる条件
- 12 時間で backfill_hours が伸びないチェーンは、そのチェーンに過去のログを出す提供元が中継に無い。そのときだけ Alchemy の鍵（P78 で 42 ネットワーク有効）のそのチェーンを paper の getLogs 先に足せるか調べる（費用 0 のまま）。
- relay_stats の live:* の pick_miss・遅さが増えたら戻す。

## 未確認
- Base の清算の位置（仮説 A／B の切り分け）：前の依頼は範囲エラーで失敗（status/rpc_answers/researcher-20261219-1400-aave-liq-base.json、`block range exceeds limit of 1000 blocks`、5,688ms）。1,000 ブロックずつ 50 本に分けて `researcher-20261219-1520-aave-liq-base-chunked` で出し直した（ブロック 72,271,000〜72,320,999）。→ 19:30 に答えで確かめた（下の「追記」）。

## 追記（researcher 12-19 19:30、RPC の答えで確かめた）
答え：wiki `status/rpc_answers/researcher-20261219-1520-aave-liq-base-chunked.json`（answered_at 12-19 17:46:03 JST、research レーン）。
- Base の Aave プール 0xA238Dd80…d1c5 の LiquidationCall（topic0 0xe413a321…5286）、ブロック 72,271,000〜72,320,999 の 50 本：**43 本が成功して 0 件、7 本がエラー**（fromBlock 0x44edff0・0x44ee3d8・0x44efb48・0x44f2e10・0x44f35e0・0x44f64c0・0x44f7078）。1 本 約 3 秒（3,068ms・2,979ms…）。
- 中継は空の eth_getLogs を別の提供元で 1 回確かめる（77f746fa）ので、0 件は本物とみる。fast_aave_small の Base の missed も 13:29 → 18:29 で 47 のまま（liqs_seen 47）。**今の Base は清算がほぼ起きていないので、Base では仮説 A／B を切り分けられない。** 14 チェーンとも 13:29 → 18:29 で missed は増えていない（計 509 のまま）。509 件は過去の一時期にまとまって起きたもの。
- 7 本のエラーは全部 blockvectra の `logs_range_too_large`（code -32602）。エラーの `data` に **`"reason": "logs_range_too_large", "max": 100, "retryable": false`** が入っている。この clone で確かめた（19:25 JST）：`RANGE_ERR.search(msg)` False・`range_limit(msg)` None・`PLAN_ERR` False・`REQUEST_SHAPE_ERR` False。中継の 285 行は `err["message"]` の文だけを見るので、この 100 を読めず、分け直しも別の提供元への回し直しもせず bot へ返している。
  - 案（費用 0、上の案に 1 行足す）：285 行で `err.get("data", {}).get("max")` が数で、`reason` に `range` を含むときはそれを上限に使う。文面の正規表現に頼らないので、blockvectra の全チェーン（Base・Arbitrum）に効く。
  - 測り方：status/rpc_answers の次の getLogs の依頼で `logs_range_too_large` が 0 本になること。fast_aave_small の arbitrum の backfill_hours（15:09 13.1 → 18:29 33.0）の伸びが速くなること。
- 遡りの進み（15:09 → 18:29、status/fast_aave_small.stats.json updated 1797672586）：arbitrum 13.1→33.0 時間、polygon 2.9→27.6、bsc 39.9→83.3、ink 31.4→45.7、avalanche 3.3→5.2、sonic 1.4→0.2（やり直し）、soneium 0.7→0.7。Ink・Polygon・Avalanche・Sonic は今も `method_not_supported`。**上の文面の案はまだ入っていない**（rpc_relay.py に該当の文字列なし）。
- 次：missed の 48% を占める Ink で切り分ける。`requests/rpc/researcher-20261219-1930-aave-liq-ink.json`（Ink の Aave プール 0x2816cf15…FEbA、ブロック 63,700,000〜64,249,999 を 1,000 ずつ 550 本＋eth_blockNumber）を出した。**未確認（答え待ち）。** Ink の getLogs も method_not_supported で落ちるなら、それ自体が「中継の research レーンに Ink の過去ログを出す提供元が無い」証拠になる（Alchemy の表には ink-mainnet がある＝rpc_relay.py 489 行）。
- 計測の穴：bot.py 243〜246 行は missed のとき数を足すだけで、借り手・ブロック・tx・「借り手の台帳に居たか・見張りに居たか」を残さない。次に清算がまとまって起きたときに A／B を分けるには、missed も log_event に `{"event":"missed","user","block","tx","in_borrowers","in_watch"}` で残すのが一番安い（費用 0、作り手／Opus 向け。この役は動いている単位を直さない）。
