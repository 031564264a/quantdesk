# ds_scout_liq_morpho_l2（DeepSeek 作り手、2026-12-14 10:53 JST、new_scout）

## なぜ
Morpho Blue は Base・Optimism・Polygon でも同じ契約アドレス（0xbbbb…ffcb）にあり、清算の実測利益はまだ誰も取れていない（既存の Morpho scout は ethereum と arbitrum だけ）。同じ清算の手口を別チェーンへ広げ、実際に稼いでいる清算人を実測（受け取った担保 − 返した債務 − ガス）で記録する。

## まねる相手（根拠）
notes/earners/mode-0x96fc3ca1.md（清算人の 24h 純益を receipt の ERC20 純増×実価格−実測ガスで出す測り方をまねた）／Morpho Blue 0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb の Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256)／既存 ds_scout_liq_morpho_eth と同じ契約でチェーンだけ変える

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0, "earners": [], "scanned": {"base": {"from": 70112646, "to": 70114145, "logs": 0}, "optimism": {"from": 160805714, "to": 160807213, "logs": 0}, "polygon": {"from": 99003625, "to": 99005124, "logs": 0}}, "error_detail": [], "chains": ["base", "optimism", "polygon"], "morpho": "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb", "note": "Morpho Blue \u306e Liquidate\uff08topic0 \u3068\u5951\u7d04\u30a2\u30c9\u30ec\u30b9\u3060\u3051\u3067\u

```

# ds_scout_liq_morpho_l2（2026-12-14 11:05 JST・DeepSeek）

## 仮説
Morpho Blue は全チェーンで同一アドレス（0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb）に配備されているので、アドレスを見つける手間なしに、同じ Liquidate ログの形で L2 の清算者を読める。既存の Morpho 清算 scout は ethereum（ds_scout_liq_morpho_eth）と arbitrum（ds_scout_l2_liq_morpho）だけなので、base・optimism・polygon の清算者はまだ記録されていない。

## 測定方法
1. `eth_getLogs({address: 0xbbbb…ffcb, topics:[Liquidate の topic0]})` を research レーンで 3 チェーンに。窓は最大 1500 ブロック、前回の last_block から継続。
2. 各 tx の receipt を読み、tx.from と tx.to の **既知トークンだけ** の ERC20 Transfer 純増を出す（担保の受け取り＝＋、債務の返済＝−）。
3. 価格は coins.llama.fi の実価格。既知トークンは USDC/USDC.e/USDT/DAI/WETH/wstETH/cbETH/cbBTC/OP/WPOL/WBTC に限定。**価格の取れない担保は 0 として数えない**（前回の scout が 3722 ドルの幻の利益を出した失敗＝未知トークンの誤評価を避ける）。
4. 実測ガス＝gasUsed×effectiveGasPrice×ネイティブ価格（base/optimism は WETH、polygon は WPOL の実価格）を引く。
5. 同じ market id（topics[1]）を同じブロックで 2 人以上が清算していれば speed_race=yes、それ以外は unknown（割り込みはしない）。

## 結論の見込み
Morpho の清算は頻度が低く、1 件のボーナスも小さい（ガス数セントの L2 で数百円規模）と予想。earners が出ても 1 人あたり 24h で 0.01〜0.5 ドル程度の見込み。出なければ「Morpho Blue の L2 清算は競争が少ないが儲けも小さい」という判断材料になり、次は同じ形で Euler v2・Silo へ広げるか、清算以外（keeper・オークション）へ移るかの根拠になる。

## 前後で比べる指標
- 変更前：base/optimism/polygon の Morpho 清算者の実測 0 件（ethereum・arbitrum のみ）
- 変更後：earners の人数、count_24h、est_profit_usd_24h、gas_usd_avg、positive/opportunities、errors
- 良し：count_24h>=3 かつ est_profit_usd_24h>0.10 ドルの清算人が 1 人以上、errors=0
- 悪し：logs は取れるのに 4 回連続 earners 空（topic0 かアドレスの誤り）、または errors が続く

## 負荷（判定役の指摘への配慮）
address で絞った getLogs 3 回＋清算 1 件あたり 2 RPC（最大 12 件/チェーン）。15 分間隔で通常 6〜30 リクエストで、既存の wide/alt（アドレス不問で数百ブロックを舐める）より軽い。バッチ（配列）要求は送らない。
