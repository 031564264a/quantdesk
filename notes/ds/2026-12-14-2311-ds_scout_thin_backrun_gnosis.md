# ds_scout_thin_backrun_gnosis（DeepSeek 作り手、2026-12-14 23:11 JST、new_scout）

## なぜ
判定の共通指示で copyable 0 人の間は新規模倣を保留し、新規清算も禁止のため、規模倣ではなく調査用 scout を1つ作る。型は試験中の thin-pool-backrun（notes/sources/nomipoyo.md）で、これまで未調査の Gnosis の薄いプールを対象に、大口 Swap で価格が歪んだ直後3ブロック以内に逆方向の戻し取引を撃っている送信者を Swap ログと receipt から拾い、P25 の条件（1件0.05ドル以上・別取引2回以上）で earners に載せる。

## まねる相手（根拠）
notes/sources/nomipoyo.md（型スキル thin-pool-backrun：大口で歪んだ薄いプールの直後に逆方向で取る型。型の出典は実在の稼ぎ手の記事なので 0→1 にはあたらない）。既存 scout の thin_backrun / thin_backrun_bsc / thin_backrun_l2 / thin_backrun_newchains は Gnosis を対象にしていないため重複しない。

## 試運転の結果
```
{"errors": 0, "chain": "gnosis", "blocks_scanned": 400, "logs_seen": 2513, "pools_seen": 377, "distortions": 2, "backruns": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners_count": 0, "excluded_single": 0, "excluded_small": 0, "earners": []}

```

# ds_scout_thin_backrun_gnosis（新規 scout、2026-12-14 23:10 JST）

## 仮説
notes/sources/nomipoyo.md の thin-pool-backrun 型：薄いプールに大口の売買が入って価格が歪むと、直後の数ブロック以内に別の主体が逆方向で戻して利益を取る。既定の scout（thin_backrun / _bsc / _l2 / _newchains）は Gnosis を対象にしていないので、Gnosis で同じ型が生きているかを測る。

## 測定方法
- research レーンの Gnosis で直近 400 ブロックの Uniswap V2/V3 Swap ログを 50 ブロックずつ取得（X-QD-Caller で名乗る）。
- 同じプールの前ログとの価格変化が 2% 以上なら歪みイベント。その後 3 ブロック以内に、別送信者が逆方向に 0.5% 以上戻すスワップをバックラン候補とする。
- 戻し tx の receipt から実測の gasUsed×effectiveGasPrice（xDAI≈1ドル）を引く。粗利益は戻し取引の既知トークン（USDC/USDT/WETH/sDAI/GNO）の金額 × 歪み率 × 0.5 の概算。
- P25 の掲載条件：1 件 0.05 ドル以上・同じ送信者で別取引 2 回以上のみ earners に載せる。単発・小額は除外理由に分けてカウント。
- 24 時間換算は 17280 ブロック（5 秒）でスケール。

## 結論の見込み
Gnosis は流動性が薄く、大口スワップで価格が歪みやすい一方、競合 bot は主要チェーンより少ないと見込む。歪みは日に数回程度、バックランが成立すれば 1 回の利益は数セント〜数十セント級。earners が 1 人でも見つかれば、次回はその相手の関数と両側取引を追随する scout に深掘りする。

## 前後で比べる指標
- earners 数（before 0 → after 1 以上）
- blocks_scanned・logs_seen・distortions・backruns・errors の初回実測
- verify 後の plausible 数（0→1）と one_sided 比率

## 注意
- 割り込み（フロントラン・サンドイッチ）はしない。ここで拾うのは「大口の後に逆方向で取る」バックランのみ。
- 推定利益は既知トークンの金額×歪み率×0.5 の粗い概算。u_earner_verify が receipt で再計算する前提。

