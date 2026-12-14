# ds_scout_polygon_earners（DeepSeek 作り手、2026-12-14 16:15 JST、fix_unit）

## なぜ
判定役 ChatGPT の指示 4（今直せない 3 単位を除くと唯一の fix 指定）に従い、Polygon の scout で from と to を区別し、0x80556d63・0xef5a2992 の完全なアドレスと証拠 tx を解決し、価格評価 0 件の主体は純益をデータなしとして内訳を残す形に直す。直したばかりでまだ成績表に出ていない ds_arb_paper_polygon・ds_scout_earners_avalanche・ds_scout_liq_newchains は選ばない（空きメモリ 148MB で新規も不可）。

## まねる相手（根拠）
notes/earners/polygon-0xafd2e429262bc62dbecd7f497a003944533383fc.md（address 0xafd2e429…、selector 0xd9f0f7f5、呼び出し先 0x25a4b842cb200e9148ff5a11babf80488c8d8b07、証拠 tx 0x4f95755d…）、同 polygon-0xb747a8d8…（selector 0x2f139e4f、呼び出し先 0xcea0bb7dc9c3ec45036642153360cf179702019c）、polygon-0xc545fecc…／0x4c74c361…／0x8b96b29e…（selector 0x8ff7337e、呼び出し先 0xbb2616bf167695d548698beb933d0fdea8f847bf）、polygon-0x657eecaf…（selector 0x765e827f、呼び出し先 0x0000000071727de22e5e9d8baf0edac6f37da032）。関数は eth_getBlockByNumber／eth_getTransactionReceipt／ERC20 Transfer ログ（0xddf252ad…）。判定役の指示 4 の対象 selector 0x80556d63・0xef5a2992。

## 試運転の結果
```
{"opportunities": 6, "est_net_usd": -9.020235, "positive": 0, "errors": 0, "chain": "polygon", "head": 99018022, "blocks_planned": 12, "blocks_ok": 12, "txs_seen": 303, "subjects_total": 272, "subjects_repeated": 26, "subjects_evaluated": 6, "receipts_tried": 15, "receipts_ok": 3, "priced_txs": 3, "unpriced_subjects": 5, "reasons": {"ok": 3, "no_visible_delta": 10, "unpriced": 0, "receipt_fail": 0, "not_processed": 0, "reverted": 2, "gas_price_unknown": 0}, "ref_targets": {}, "unresolved_targets

```

# ds_scout_polygon_earners の修正（2026-12-14、3/4 回目・判定役 ChatGPT の指示 4）

## 変更点
- ref_targets: 0x80556d63 / 0xef5a2992 を観測窓で見つけたら from / to の完全なアドレス・証拠 tx・block を残す。見つからない回は selector を unresolved_targets に並べ、addr=null は記録しない。
- 送信者(from)と呼び出し先(to)を別項目に。キーは (from, to, selector) で、u_scout_tx_earners の同じ組と突き合わせられる形にした。
- 価格評価が 0 件の主体は est_profit_usd_24h=null・status=unpriced（データなし）とし、earners には載せず subjects 側に残す。
- reasons に no_visible_delta / unpriced / receipt_fail / not_processed / reverted / gas_price_unknown を全対象分カウント。
- priority_progress: notes/earners にある Polygon の稼ぎ手 8 件（0xafd2e429…, 0xb747a8d8…, 0xc545fecc…, 0x4c74c361…, 0x8b96b29e…, 0xa1ab1c84…, 0x657eecaf…, 0x924c7387…）の txs / priced_txs を累計で持つ。
- 累計は .get(k, 0) で初期化（別 scout で出た KeyError と同じ轍を踏まない）。

## 仮説
- これまで priced_txs 0 が続いていたのは「価格が取れないトークンを含む主体を丸ごと捨てていた」ため。評価できた分だけを出し、残りを内訳に落とせば、plausible に進める候補が出る。
- Polygon の利益主体は (from, to, selector) の組で見ると繰り返しが出る。addr だけ／selector だけの記録では同一主体を取り違える。

## 測定方法
- research/polygon の直近 12 ブロック（約 24 秒）を eth_getBlockByNumber(True) で読み、input>=10 の tx だけを (from,to,selector) で集計。count>=2 か PRIORITY 一致の主体を最大 6 件、各 3 tx まで receipt を取る。
- 価格は api.dexscreener.com（polygon のペア、流動性 3,000 ドル以上）→ api.geckoterminal.com の順、decimals は eth_call(0x313ce567)。POL の価格は WMATIC の実価格。
- 24h は外挿（factor = min(60, 86400/(blocks_ok×2s))、extrapolated=true）。est_net_usd / positive は実測のみで数える。
- 送信・署名はしない。RPC は中継の research レーン、X-QD-Caller で単位名を名乗る。

## 結論の見込み
- priced_txs>0 の主体が 1 件でも出れば、u_earner_verify に渡せる候補になる。0 が続くなら原因は「観測窓が短く評価対象が薄い」か「unpriced が多い」のどちらかで、reasons の内訳で切り分けられる。

## 前後で比べる指標
- priced_txs（前 0 → 後）
- receipts_ok / receipts_tried（目標 0.9 以上）
- unpriced_subjects と reasons の内訳（前 未記録 → 後 全対象分）
- unresolved_targets（0x80556d63・0xef5a2992 が埋まるか）
- priority_progress 8 件の priced_txs（前 0 → 後）
- earners の数と est_profit_usd_observed の符号
- elapsed_sec（60 秒以内）

