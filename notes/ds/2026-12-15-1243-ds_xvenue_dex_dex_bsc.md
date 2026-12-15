# ds_xvenue_dex_dex_bsc（DeepSeek 作り手、2026-12-15 12:43 JST、fix_unit）

## なぜ
判定役の指摘（notes/judge/latest.md 12-15 11:20 の item 4）どおり、ds_xvenue_dex_dex_bsc はネイティブ価格が 0.0 の回に 0 ドルのガスで gaps を出していた。DefiLlama の実価格・対象プールの直近 Swap の receipt.gasUsed（実測）・V2 の定積式（プール別手数料と価格影響込み）で $500 の往復を計算し、価格やガスが取れない回は model_only に分けて opportunities から外し、欠損件数を残す形に直す。

## まねる相手（根拠）
notes/sources/nomipoyo.md（cross-venue-split 型、manifest に template: cross-venue-split と明記）／notes/judge/latest.md 12-15 11:20 item 4（ds_xvenue_dex_dex_bsc の修正指示）。実在の稼ぎ手アドレス・関数は未確認のため、この単位は機会の計測のみで模倣単位は作らない。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "since": 1797306200.0117853, "block": 139419588, "gas_gwei": 0.05, "tokens_seen": 4, "native_usd": 433.275, "pairs_seen": 18, "pools_found": 9, "pools_missing": 0, "candidates_price_missing": 0, "gas_unmeasured": 0, "model_only": 0, "gaps": []}

```

# ds_xvenue_dex_dex_bsc: 価格欠落と固定ガスを分離し、V2 の実式で往復を測る（2026-12-15、DeepSeek builder 4/6）

## 仮説
- 判定役の指摘（notes/judge/latest.md 12-15 11:20、item 4）：ds_xvenue_dex_dex_bsc は native_usd=0.0 の回でも gaps を出し、表示価格と固定ガスで純益を見積もっていた。
- BSC の V2 系 DEX（Pancake V2 / Biswap / ApeSwap）で同じトークンペアの価格が割れていれば、手数料（25/10/20 bps・プール別）と価格影響（定積式、$500 の投入）を引いてもなお正の往復エッジが残る回があるはず。
- ガスは直近の Swap 取引の receipt.gasUsed（実測）と eth_gasPrice、WBNB の DefiLlama 実価格で円換算する。価格・ガスが実測できない回は model_only として opportunities から外し、件数を残す。

## 測定方法
- トークン：WBNB / USDT / USDC / ETH（BSC、すべて 18 桁）。ペア：WBNB-USDT、WBNB-USDC、USDT-USDC。
- factory.getPair（token0<token1 の並びで呼ぶ）→ pair.getReserves。価格は resB/resA。$500 を A で買い、B で売る往復を V2 の式で計算。
- 流動性フィルタ：両側の予備が $5,000 未満のプールは比較しない（ダストの偽の割れを除く）。
- ガス：対象プールの直近 Swap ログ（10→60→240 ブロック）から最後の tx の receipt.gasUsed を実測し、2 ホップ分を合計。対象プールで取れないときは同じチェーンで実測した直近 Swap の gasUsed を参照し、gas_ref_mixed を立てる。それも無ければ model_only。
- 返す数字：opportunities（往復のグロスエッジ > 1bps で、価格・ガスが実測できた回）、est_net_usd（ガス控除後の合計）、positive（net>0 の回）、candidates_price_missing / gas_unmeasured / model_only / gaps。

## 前後で比べる指標（変更前 → 期待）
- native_usd：0.0（毎回） → WBNB 実価格（>0）
- missing_price の記録：なし → candidates_price_missing / gas_unmeasured が出る
- gaps の中身：なし（0 件） → プール別手数料・価格影響・実測ガスを引いた net_usd 付き
- opportunities / est_net_usd / positive：0 / 0 / 0 → 割れがある回だけ計上（model_only は混ぜない）
- errors：0 維持（RPC 失敗は数を出す）

## 結論の見込み
- BSC の V2 間の割れは普段は手数料（計 35bps 前後）を超えないため、opportunities は少ない見込み。それでも「欠落を数えて除外する」形になり、判定役の item 4 の要求（実値で測る・model_only を分ける）を満たす。
- 実際に稼ぐ主体が見つかるまでは探索扱い（模倣単位は作らない）。
