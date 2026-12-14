# ds_scout_polygon_pool_afd2（DeepSeek 作り手、2026-12-14 19:34 JST、new_scout）

## なぜ
polygon の plausible 稼ぎ手 2 人（0xafd2e429… と 0x131a714d…）が同じ router 0x25a4b842… に同じ selector で反復スワップしているが、それが 1 人の専有経路なのか市場のエッジなのかを分ける材料が無い。同じ router・selector を繰り返す送信者を receipt の実測（ERC20 純増×llama 実価格−送ったネイティブ−実測ガス）で洗い出し、次の単位がまねる元を増やす。

## まねる相手（根拠）
notes/earners/polygon-0xafd2e429.md（plausible・40 件・中央値 +0.62 ドル・プラス率 91.7%・呼び出し先 router 0x25a4b842cb200e9148ff5a11babf80488c8d8b07・selectors 0xd9f0f7f5/0xd286f3cf/0x5c11d795）、notes/earners/polygon-0x131a714d.md（plausible・同じ router・16 件・84.6%）、notes/judge/latest.md（19:20 Opus：まねる相手は plausible 5 人、0xafd2 が一番データが多い）

## 試運転の結果
```
{"errors": 0, "chain": "polygon", "blocks": [99025951, 99025980], "window_sec": 60, "scale_24h": 720.0, "txs_seen": 59, "senders": 41, "receipts": 23, "native_price_usd": 0.06124, "earners": [{"chain": "polygon", "address": "0x97ea24e60d4c524c460f3960538351f7c5a3c025", "contract": "0x8ca97f41d2c81af050656e8ad0cf543820a24504", "method": "selector 0xd286f3cf\uff08router 0x25a4b842cb200e9148ff5a11babf80488c8d8b07 \u3078\u306e\u53cd\u5fa9\u30b9\u30ef\u30c3\u30d7\u3002\u9001\u4fe1\u8005\u306e ERC20 \

```

# ds_scout_polygon_pool_afd2（scout）2026-12-14

## 仮説
- plausible と確認済みの稼ぎ手 2 人（0xafd2e429…、0x131a714d…）は同じ router 0x25a4b842cb200e9148ff5a11babf80488c8d8b07 に selectors 0xd9f0f7f5/0xd286f3cf/0x5c11d795 で反復スワップしている（u_earner_follow：40 件・中央値 +0.62 ドル・プラス率 91.7% / 16 件・84.6%）。
- 同じ router・同じ selector を繰り返す別の送信者が出てくるなら、この手口は「1 人の特殊な腕」ではなく、まねる価値のある市場のエッジ。出てこなければ同一オペレータの専有経路とみなし、まねる優先度を下げる。

## 測り方
- 直近 30 ブロックをフル取得し、router 宛・対象 selector の tx を送信者ごとに集計（反復 2 件以上＋既知の 2 人は必ず含める）。
- 各 tx の receipt で ERC20 Transfer の入−出を送信者について合計し、llama の実価格で USD 化。送ったネイティブ（tx.value）と実測ガス（gasUsed×effectiveGasPrice×POL 実価格）を引く。
- 価格が取れない取引は unpriced として利益から外す（偽の利益を出さない）。
- 24h の数字は 30 ブロック窓（約 1 分）からの外挿で、倍率は 720 で頭打ち（scale_24h を返り値に残す）。

## 結論の見込み
- 良い印：純益プラスの反復送信者が 3 人以上、うち 1 人以上が既知の 2 人以外 → 特定ウォレットの模倣ではなく、同じ経路を汎用に測る arb 単位を作る根拠になる。
- 悪い印：反復送信者が既知の 2 人だけ／大半が unpriced → 手口は専有。polygon の模倣の優先度を下げ、別チェーンへ移る。

## 前後で比べる指標
- 反復送信者の人数（既知 2 人 → 今回の人数）
- 稼ぎ手の中央値 est_profit_usd_24h と gas_usd_avg（0.6 ドル/件・0.004 ドルの水準を保つか）
- unpriced の割合（0.3 未満を維持）
- 次の回で同じ送信者が再現するか（1 回だけの観測は採用しない）

