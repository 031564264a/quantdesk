# ds_scout_polygon_earners（DeepSeek 作り手、2026-12-14 15:36 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md）の DeepSeek への指示5が最優先で、『現行版の観測を継続し、次は 0x80556d63・0xef5a2992 の既存証拠取引を優先。u_scout_tx_earners と同じ取引で損益の差を説明し、外挿値を観測利益に混ぜない』とある。直したばかりで弾かれる ds_arb_paper_polygon と ds_scout_earners_avalanche は触らず、指示に沿って scout を1つ直す。

## まねる相手（根拠）
notes/earners/polygon-0xb747a8d8.md（0xb747a8d880cd93ead455e054e1400347bb6de77c → 0xcea0bb7dc9c3ec45036642153360cf179702019c、selector 0x2f139e4f、1700回・推定 -2.45ドル）と notes/earners/polygon-0x657eecaf.md（0x657eecaf94a46f00c68551c787876cebd569f0d9 → 0x0000000071727de22e5e9d8baf0edac6f37da032、selector 0x765e827f、450回）が根拠。両ノートの数字は外挿と観測が混ざっているため、判定役の指示どおり 0x80556d63・0xef5a2992 の既存証拠取引を receipt で先に確かめ、(送信者, 呼び出し先, selector) の組ごとに observed と extrapolated を分離して出す。

## 試運転の結果
```
{"opportunities": 7, "est_net_usd": -0.034001, "positive": 0, "errors": 0, "earners": [{"chain": "polygon", "address": "0xb806cc74766c8d0627343b713881f86994f0f1e5", "contract": "0xf7cc8e49562f8d25f1252b2ee52c5dda6912fbda", "method": "selector 0x5efd6f04\uff08\u540c\u4e00 (\u9001\u4fe1\u8005, \u547c\u3073\u51fa\u3057\u5148, selector) \u306e\u7e70\u308a\u8fd4\u3057\u3002\u5229\u76ca\uff1dreceipt \u306e ERC20 \u7d14\u5897\u00d7\u5b9f\u4fa1\u683c\u2212\u5b9f\u6e2c\u30ac\u30b9\uff09", "count_24h": 48

```

# ds_scout_polygon_earners の修正（2026-12-14、判定役の指示5に沿う）

## 仮説
notes/earners の Polygon の数字（例 polygon-0xb747a8d8.md：1700回・推定 -2.45ドル、polygon-0x657eecaf.md：450回）は、
観測窓からの外挿と receipt 実測が混ざっているため、u_scout_tx_earners と同じ取引でも損益が一致しない。
優先 selector（0x80556d63・0xef5a2992）を receipt で先に実測し、observed と extrapolated を分ければ、
差を「価格源」「unpriced のトークン」「見えない内部送金」に切り分けられる。

## 測定方法
- research レーン（http://127.0.0.1:8545/research/polygon、X-QD-Caller: ds_scout_polygon_earners）で直近 20 ブロックの tx を読む。
- 主体 = (送信者, 呼び出し先, selector)。優先 selector を先に、次に回数 2 回以上のものを receipt（合計 14 件まで）。
- 利益 = receipt の Transfer 純増（送信者視点、WMATIC の Withdrawal/Deposit で POL を補正）× dexscreener 実価格 − 実測ガス（gasUsed×effectiveGasPrice×POL 実価格）。
- 価格か decimals が取れないトークンは unpriced として除く（過小評価側）。ネイティブの内部送金・unwrap は見えないので過小。
- observed（実測合計）と est_profit_usd_24h（外挿、factor = 86400/観測秒、上限 60 倍）を別欄にする。

## 結論の見込み
優先 selector の 2 つが価格付きで評価できれば、同じ取引について「u_scout_tx_earners の推定」と「こちらの実測」の差を unpriced と価格源で説明できる。
差が説明できなければ、ノートの数字は外挿だけで、まねる根拠にならないと判断する。

## 変更の前後で比べる指標
- priority_checked_count（0 → 2）
- subjects_priced（0 → 3）
- unpriced_txs（→ 3 以下）
- positive（0 → 1 以上）、est_net_usd（観測合計、0 → プラス）
- errors が blocks_ok を上回らないこと（research レーンの枠切れの検知）

## 触らないこと
送信・署名・鍵・ファイル操作はしない。サンドイッチ・フロントラン・オラクル操作はしない。
speed_race は unknown（この scout は速さを競わない）。

