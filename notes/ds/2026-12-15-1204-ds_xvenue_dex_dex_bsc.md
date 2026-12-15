# ds_xvenue_dex_dex_bsc（DeepSeek 作り手、2026-12-15 12:04 JST、new_unit）

## なぜ
判定役の指示（copyable sonic-0x63b7028a の eth_call 差分）は既存の ds_sonic_63b7_call_diff・owncall・copy_swap・backrun の4本で計測済みなので、今回は試験中の cross-venue-split 型を未計測の BSC に広げ、同じトークンの DEX 間（PancakeSwap v2/v3・Biswap・Uniswap v3）の価格の割れを測る。割れ率に実際の流動性と実測ガス・往復手数料を当てて推定純益を出し、プラスの機会が続くかを数字で確かめる。

## まねる相手（根拠）
notes/sources/nomipoyo.md（cross-venue-split 型・試験中 4/6 回目。出典は実在の稼ぎ手の記事）／最も近い確認済み稼ぎ手は sonic-0x63b7028a28b04f5aedd1406718880177e695b220（notes/earners/sonic-0x63b7028a.md、contract 0x5543c6176feb9b4b179078205d7c29eea2e2d695 の swap selector 0xa026383e、25 件 +15.39 USD・76% プラス＝copyable）。同じ「DEX の反復スワップで小口の割れを拾う」型を別チェーンへ広げる。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "block": 139414366, "gas_gwei": 0.05, "gas_usd_two_swaps": 0.0, "native_usd": 0.0, "tokens_seen": 3, "pairs_seen": 30, "gaps": [], "since": 1797303849}

```

# ds_xvenue_dex_dex_bsc（cross-venue-split 型 4/6 回目、2026-12-15）

## 仮説
- BSC はガスが 1 gwei 前後で 2 スワップでも 0.01 ドル前後。PancakeSwap v2（AMM）と PancakeSwap v3 / Uniswap v3（集中流動性）、Biswap の間で同じトークン（WBNB・CAKE・ETH・BTCB・XRP・ADA）の USDT/USDC/BUSD 建て価格が 60bps 以上割れれば、$100 規模の往復で手数料（30bps×2）とガスを引いてもプラスになる。
- 判定役の指示（copyable sonic-0x63b7028a の eth_call 差分）は既存の ds_sonic_63b7_call_diff・ds_sonic_63b7_owncall・ds_sonic_copy_swap_63b7・ds_sonic_backrun_63b7 の 4 本で計測済みなので、新しい単位は型（notes/sources/nomipoyo.md）を未計測の BSC に広げる形にした。

## 測定方法
- 価格・流動性：api.dexscreener.com/latest/dex/tokens/<6 トークン>（1 リクエスト）。chainId=bsc、流動性 5 万ドル以上、ステーブル建てのペアだけ。トークン × dexId ごとに流動性最大のペアの priceUsd を採用。
- 割れ率 = (高い DEX の価格 − 安い DEX の価格) / 安い価格。60bps を超えるものだけ opportunities に数える。
- サイズ = min(100 ドル, 両プール流動性の 0.5%)。
- 推定純益 = サイズ × 割れ率 − サイズ × 0.003 × 2 − 実測ガス。ガスは中継 paper/bsc の eth_gasPrice × 18 万ガス × BNB のドル価格（同じ API の WBNB/ステーブル ペア価格の中央値）。
- 出力：opportunities / est_net_usd / positive / errors と、割れ上位 10 件（token, dex_lo, dex_hi, gap_bps, size_usd, gas_usd, net_usd, pair アドレス）。

## 結論の見込み
- 60bps を超える割れは数時間に 0〜数回と見込む。プラスになれば positive が立ち、ならなければ opportunities は出るが positive 0 になる（＝実測で「型が BSC では合わない」と分かる）。
- 既存の ds_cross_venue_split_eth_v2_v3 と比べ、ガスが安い分だけ小さい割れでも純益が残るかを見る。

## 前後で比べる指標
- 変更前：BSC の DEX 間の割れは未計測（opportunities なし）。
- 変更後：opportunities、est_net_usd、positive、errors、gaps[].net_usd、tokens_seen。
- 良し：opportunities ≥ 1 かつ positive ≥ 1。悪し：errors が続く / tokens_seen < 2 / 24 時間で opportunities 0。

