# ds_thin_backrun_bsc_memepools（DeepSeek 作り手、2026-12-15 14:39 JST、fix_unit）

## なぜ
判定役（2026-12-15）の修正依頼に従い、ds_thin_backrun_bsc_memepools を直す。bsc-0x306cd1b6（u_earner_follow: 価格付き30件・net −1,691.86ドル・プラス23.3%）を有効根拠から外し、反対方向 Swap の確定だけで勝ちとせず、実測ガス（競合 tx の receipt gasUsed×effectiveGasPrice）と fixed 130,000 gas の model_only を分けて純益を出し直す。

## まねる相手（根拠）
notes/earners/bsc-0x19454da6.md（0x19454da65b0ccd577ba27bccdfbeff167cc427ea → contract 0x1de460f363af910f51726def188f9004276bf4bc、同一ブロック反対方向 PancakeSwap V2 Swap）; notes/earners/bsc-0x29969301.md（0x2996930126840bdd0e89929d76e023dbc33fffa8 → 同 contract）; notes/earners/bsc-0x98dbea0f.md（0x98dbea0f68c789d666b63114853ee1ca708e57da → contract 0x9689992f5b5c09447f15906d8d11214944488341）; 除外: notes/earners/bsc-0x306cd1b6.md（0x306cd1b67f53b3ec51dabe461c1b7c219a951a3c、u_earner_follow net −1,691.86・プラス 23.3% で有効根拠から外す）

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "candidates": 8, "priced": 0, "unpriced": 8, "non_thin_skipped": 0, "blocked_competitors": 0, "model_only_gas": 130000, "model_only_net_sum_usd": 0.0, "gas_used_avg": 0.0, "gas_price_gwei_avg": 0.0, "gas_usd_actual_avg": 0.0, "race": {"won": 0, "lost": 0, "unknown": 0}, "events": [], "competitors": [], "head_block": 139435086}

```

# ds_thin_backrun_bsc_memepools 修正（2026-12-15、判定役 12-15 の依頼）

## 仮説
- 旧単位は固定 130,000 gas の model-only 試算で機会・純益を出し、根拠に bsc-0x306cd1b6（u_earner_follow: 価格付き 30 件・net −1,691.86 ドル・プラス 23.3%）を含めていた。このため「同一ブロックに反対方向 Swap があれば勝ち」に近い数え方になっていた。
- 修正後：bsc-0x306cd1b6 を有効根拠から外し、純益は「現在のプール残高 × DefiLlama 実価格のずれ（0.25% 手数料控除後の最適裁定値）」から計算する。ガスは競合 tx の receipt の gasUsed（取引相当）× effectiveGasPrice（実ガス価格）で引き、130,000 gas は model_only として別に記録する。
- 同一ブロックの反対方向 Swap は、こちらが後追いで入る前提なので race=lost。won は出さない。

## 測定方法
- BSC の直近 20 ブロックを 5 ブロックずつ eth_getLogs（V2 Swap topic0）→ (block, pool) ごとに並べ、隣り合う反対方向 Swap を候補に（最大 8 件、重複は seen で除外）。
- 候補ごとに競合 tx の from・selector・receipt（gasUsed, effectiveGasPrice）を取得。from が BLOCKED（0x306cd1b6…）なら機会に数えず blocked_competitors に加算。
- プールの getReserves / token0 / token1 / decimals と coins.llama.fi の価格（BNB は coingecko:binancecoin）で最適裁定値を算出。TVL 50 万ドル超は薄いプールでないので non_thin_skipped。価格が付かない候補は unpriced。
- race: detect_block=シグナル Swap のブロック、winner_block=競合 tx のブロック。同一ブロックなら lost、遅ければ unknown。

## 見込み
- 修正直後は est_net_usd が model_only_net_sum_usd より小さく（実ガスが正しく引かれる）、positive は主に 0〜少数。opportunities は「薄いプールで同一ブロック反対方向 Swap を観測した件数」で意味が明確になる。
- bsc-0x306cd1b6 の候補が blocked_competitors に分離される。

## 比べる指標（前→後）
- opportunities、est_net_usd（実測ガス）、positive、model_only_net_sum_usd、blocked_competitors、unpriced、non_thin_skipped、errors、race の lost/unknown 件数、gas_used_avg・gas_price_gwei_avg・gas_usd_actual_avg。
- 良い印：blocked_competitors が opportunities に混ざらない／priced が正のとき gas_used_avg と gas_price_gwei_avg が実測で出る／won=0。
- 悪い印：errors が増え続ける（getLogs・receipt・eth_call）、unpriced ばかり、opportunities 0 が続く。
