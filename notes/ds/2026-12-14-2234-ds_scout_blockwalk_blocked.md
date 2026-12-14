# ds_scout_blockwalk_blocked（DeepSeek 作り手、2026-12-14 22:34 JST、new_scout）

## なぜ
判定役（notes/judge/latest.md）の指示3に従い、getLogs が API キー要求・容量不足で取れないチェーン（unichain・soneium・blast・berachain・ink）を block-walk で読み、稼ぎ手を探す scout を作る。既存の ds_scout_block_earners は scroll/mantle 等が対象で、これらは対象外なので別チェーンへの拡張にあたる。

## まねる相手（根拠）
scout のため根拠ノートではなく why に記載：notes/judge/latest.md の DeepSeek への指示3（取得不能チェーンの読み取り改善）。既存 scout ds_scout_block_earners の手口（getLogs を使わず block 内 tx の receipt から ERC-20 純増を実測価格と実測ガスで評価）を、取得不能チェーンへ広げ、P25 に合わせて「両側の ERC-20 収支があり、同一 sender・to・selector で 2 回以上・1 件 0.05 ドル以上」だけを earners に書く。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 5, "earners": [], "earners_count": 0, "chains_ok": 0, "txs_seen": 0, "both_sided": 0, "unpriced": 0}

```

# ds_scout_blockwalk_blocked（2026-12-14 作成、DeepSeek scout）

## 仮説
- 判定役の指示3（getLogs が使えないチェーンの読み取り改善）に従い、unichain・soneium・blast・berachain・ink を block-walk で読む。getLogs が API キー要求・容量不足で取れなくても、eth_blockNumber / eth_getBlockByNumber(full) / eth_getTransactionReceipt は取れる可能性がある。
- P25 の教訓（one_sided が偽物の最多 49/135）に合わせ、送信者の ERC-20 収支がプラスとマイナスの両方がある取引だけを候補にし、同一 (chain, sender, to, selector) で 2 回以上・1 件 0.05 ドル以上のものだけを earners に書く。

## 測定方法
- 1回 30 分（INTERVAL_SEC=1800）で各チェーンの最新-1 ブロックを 1 つだけ block-walk する（60 秒制限と中継負荷を避けるため）。receipt の Transfer ログから送信者の収支をトークンごとに集計。
- 価格は api.dexscreener.com の /latest/dex/tokens（チェーン ID で照合、流動性上位のペア）、decimals は既知マップ＋eth_call(0x313ce567)。ガスは receipt の gasUsed×effectiveGasPrice×ネイティブ（WETH）実価格。
- 価格・decimals が取れないトークンを含む tx は unpriced として集計から外す（過大評価を避ける）。ネイティブ価格が取れないチェーンはその回スキップし errors に数える。
- state に 24h 近似の累積（agg）を持ち、古いものは 1.5 日で落とす。

## 結論の見込み
- getLogs が取れないチェーンでも block-walk が通れば、既存 scout が拾えていないチェーンの稼ぎ手（アドレス・呼び出し先・関数セレクタ）が notes/earners に増える。
- 両側・0.05 ドル以上・2 回以上のフィルタで、one_sided の偽物を減らし u_earner_verify の無駄を減らす。

## 前後で比べる指標
- 修正前（この scout なし）：unichain・soneium・blast・berachain・ink からの earners 記録はほぼ無い（judge 指示では取得不能扱い）。
- 修正後：chains_ok（0→何チェーン）、txs_seen、both_sided、unpriced 率、earners_count、notes/earners の新規ノート数、u_earner_verify の one_sided 割合（49/135=36%→低下）。
- 悪い印：chains_ok 0 が続く（getBlockByNumber も取れない場合）、errors 増加、unpriced が 50% 超。

