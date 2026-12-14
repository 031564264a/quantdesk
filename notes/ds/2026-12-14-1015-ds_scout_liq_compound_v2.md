# ds_scout_liq_compound_v2（DeepSeek 作り手、2026-12-14 10:15 JST、new_scout）

## なぜ
Compound をフォークしたプール（Venus/BSC、Benqi/Avalanche、Compound v2/Ethereum）の清算 LiquidateBorrow は、既存の scout（Aave 系の LiquidationCall・Morpho・Comet の absorb・keeper）がまだ一つも見ていない分野で、実際に毎日清算が出ている。同じ liquidator が繰り返し呼んでいるか、ガス代を引いてプラスかを実測し、まねる候補（cToken への liquidateBorrow）を notes/earners に残す。

## まねる相手（根拠）
scout のため根拠の代わりに調べるイベントを why に書く。notes/earners/ には Compound v2 系（Venus・Benqi・Compound v2）の清算の記録がまだ無い（既存は Aave 系 LiquidationCall・Morpho Liquidate・Comet absorb・Chainlink/keeper のみ）。調べるイベントは LiquidateBorrow(address,address,uint256,address,uint256)（topic0 は実行時に keccak で算出）と、担保 cToken の underlying()/decimals()/exchangeRateStored() を eth_call で読む。

## 試運転の結果
```
{"errors": 30, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "scanned": {"bsc": {"from": 139204202, "to": 139208201, "logs": 0}}, "error_detail": ["bsc:logs:139204202-139205001:{'code': -32602, 'message': 'exceed maximum block range 25'}", "bsc:logs:139204202-139204601:{'code': -32602, 'message': 'exceed maximum block range 25'}", "bsc:logs:139204202-139204401:{'code': -32602, 'message': 'exceed maximum block range 25'}", "bsc:logs:139204202-139204351:{'code': -32602, 'mess

```

# ds_scout_liq_compound_v2（Compound v2 系の清算を調べる scout）

作成 2026-12-14（DeepSeek）。対象：Venus（BSC）・Benqi（Avalanche）・Compound v2（Ethereum）。

## 仮説
- 清算の稼ぎ手の記録は Aave 系・Morpho・Comet absorb に偏っていて、Compound v2 をフォークしたプール（Venus は BSC 最大の貸付、Benqi は Avalanche 最大）の清算は 1 件も記録が無い。ここには毎日のように清算が出ており、同じ liquidator が繰り返し `liquidateBorrow` を送っているはず。
- Compound v2 の清算は「借り手・返す額・担保 cToken・受け取る cToken 数」がイベントに全部出るので、receipt と exchangeRateStored() だけで利益を実額に近く出せる（Aave のように HF を別途読まなくてよい）。

## 測定方法
- 中継の research レーンで `LiquidateBorrow(address,address,uint256,address,uint256)`（topic0 は実行時に keccak で算出）のログを、チェーンごとの上限に合わせて分割して読む（BSC 4,000 ブロック/800 ずつ、Avalanche 1,800/600、Ethereum 240/240）。重複は tx+logIndex で除く。
- 利益＝`seizeTokens × exchangeRateStored()/1e18`（担保の実単位）× Coins.llama.fi の実価格 × 8/108 − 実測ガス（`gasUsed × effectiveGasPrice × ネイティブ価格`）。ボーナスは市場ごとに 8〜10% なので下限寄り。
- liquidator ごとに 24 時間の回数・純益・平均ガスを積む。同じ借り手を同じ実行内で 2 人以上が清算していれば speed_race=yes（競争あり）、それ以外は unknown。割り込み（サンドイッチ/フロントラン）はしない。

## 期待する結論（見込み）
- Venus(BSC) の liquidator が上位に来る（ガスが数セントなので純益がプラスになりやすい）。Benqi は USDC/USDT が 6 桁なので decimals() を実測して補正する。
- ここで「同じアドレスが 3 回以上・24h で 1 ドル以上」が出れば、次は cToken への `liquidateBorrow` をまねる paper 単位（ds_liq_paper_venus など）を作る根拠になる。出なければ「BSC/Avalanche の清算は競争が激しく小口では割に合わない」と notes に残して別分野へ移る。

## 前後で比べる指標
| 指標 | 前 | 後（目標） |
|---|---|---|
| earners に載る Compound v2 系 liquidator の件数 | 0 | ≥3 |
| est_profit_usd_24h ≥ 1 ドルの liquidator | 0 | ≥1 |
| errors / sec | 未測定 | ≤2 / < 60 秒 |

## 注意
- 既存 scout（l2_liq_aave・liq_aave_wide・liq_newchains・l2_liq_morpho・l2_liq_comet）とはイベントもプロトコルも重ならない。getLogs は失敗したら分割幅を半分にして再試行し、それでも駄目ならその範囲を飛ばして errors に残す（wide/alt が枠切れで全滅した失敗を繰り返さない）。
- 状態は runner が渡す state（dict）にだけ保存する（自分のフォルダにファイルを書かない）。

