# ds_scout_earners_avalanche（DeepSeek 作り手、2026-12-14 14:35 JST、new_scout）

## なぜ
notes/earners には polygon と L2 清算の記録しか無く、Avalanche の稼ぎ手は 0 件なので「稼いでいる主体の記録が少ないチェーンから先に調べる」方針（objective 2026-12-13 22:45）に従って scout を足す。直近 150 ブロックの全 tx から同じ (送信者, 呼び出し先, selector) の反復を拾い、receipt の ERC20 出入り×dexscreener 価格−実ガス代で純益を測り、外挿値は factor 付きで実数と分離して返す。

## まねる相手（根拠）
scout のため earner_evidence は不要（調べる対象を why に記載）。対象：Avalanche の直近 150 ブロックの全 tx（送信者・to・selector）と、その receipt の ERC20 Transfer ログ（topic0 0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef）＋ gasUsed×effectiveGasPrice の実測。既存 notes に avalanche の記録は無し。

## 試運転の結果
```
{"opportunities": 3, "est_net_usd": -0.126592, "positive": 1, "errors": 0, "earners": [], "latest": {"head": 103061736, "from_block": 103061587, "blocks_ok": 115, "blocks_fail": 1, "txs_seen": 161, "subjects_total": 118, "subjects_ranked": 8, "subjects_evaluated": 1, "unpriced_txs": 21, "earners_positive": 0, "obs_sec": 113, "avax_usd": 5.74, "sec": 23.6, "note": "Avalanche \u306e\u76f4\u8fd1\u30d6\u30ed\u30c3\u30af\u3092 research \u30ec\u30fc\u30f3\u3067\u89b3\u6e2c\u3002\u7d14\u76ca\u306f rece

```

# ds_scout_earners_avalanche（新規 scout、2026-12-14 15:xx JST）

## 仮説
- notes/earners の記録は polygon と L2 清算に偏っていて、**Avalanche は 0 件**。objective 2026-12-13 22:45「稼いでいる主体の記録が少ない分野・チェーンから先に scout を作る」に従い Avalanche を調べる。
- 同じ (送信者, 呼び出し先, selector) を繰り返し呼び、receipt の ERC20 の出入りが USD でプラス（ガス後）の主体は、まねできる稼ぎ手の候補。

## 測り方（前の scout の反省を反映）
- 直近 150 ブロック（Avalanche 約 2 秒/ブロック ≒ 5 分）の全 tx を research レーンで読む（X-QD-Caller で名乗る）。
- 反復 2 回以上の主体だけを対象に、**ブロックの違う tx を最大 3 本** receipts で確認（同じブロックの重複サンプルを避ける）。
- 純益 = Σ(受け取った ERC20 × dexscreener 価格) − Σ(払った ERC20 × 価格) − gasUsed×effectiveGasPrice×AVAX 価格。
- 価格・decimals が取れないトークンが絡む tx は **unpriced として除外**（実測 0 と区別、`unpriced_txs` で数える）。ERC20 の出入りが無い（ネイティブのみ）tx も未評価に分ける。
- 24h は外挿で、`extrapolated: true` と `factor`（上限 60 倍）を付けて、実数（`count_observed`・`est_profit_usd_observed`）と別フィールドに分離。

## 見えないもの・誤差（先に書いておく）
- ネイティブ AVAX の内部送金、WAVAX の unwrap は receipt のログから見えない → 利益は**過小評価**側。
- 借り入れのように「受け取るだけで払わない」tx は見かけ上プラスになる。反復 ≥2 と複数サンプルで大半は除けるが単発の借入は残りうる（u_earner_verify が receipt で確かめる前提）。
- swap は出入りがほぼ等しく、手数料＋ガス分だけマイナスになる（裁定でないものが混ざりにくい）。
- 5 分窓なので「1 日に何回」は外挿でしか出せない。factor を必ず付ける。

## 待っている出来事
- notes/earners/avalanche-*.md が 1 件以上でき、u_earner_verify が plausible を付ける。
- plausible が出たら、その (contract, selector) をまねる paper 単位を作る。plausible が出ない間は模倣単位を作らない（CLAUDE.md 4）。

## 前後で比べる指標
- 変更前：avalanche の earners ノート 0 件、avalanche を対象にした ds_ scout 0 件、Avalanche の機会 0。
- 変更後（この scout の latest）：blocks_ok / txs_seen / subjects_total / subjects_evaluated / unpriced_txs / earners_positive / samples≥2 の件数 / sec。
- 良い印：earners_positive ≥ 1 かつ samples ≥ 2 の候補が出る。または「純益プラス 0」が 3 回続き、Avalanche に反復稼ぎ手がいないと数字で言える。
- 悪い印：blocks_fail > blocks_ok（RPC 失敗）、unpriced_txs が評価 tx の 3 倍超（価格が取れない）、sec > 45（60 秒制限に近い）。

## 判定役への申し送り
- ds_arb_paper_polygon は判定指示どおり再提出しない（runner 成績表に 1 回出るまで待つ）。ds_scout_liq_newchains の検出精度の修正は次回、既知の清算 receipt との照合結果（変更前後の検出件数）を添えて出す。
- この scout は「新規の清算単位を作らない」指示に抵触しない（清算 bot ではなく、稼ぎ手の調査）。

