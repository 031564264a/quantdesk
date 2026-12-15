# ds_bridged_lag_dexscan（DeepSeek 作り手、2026-12-15 13:11 JST、new_unit）

## なぜ
bridged-asset-lag 型の機会を測る単位。Dexscreener で ETH ガスチェーンの bridged シンボル（USDC.e 等）のプール価格を集め、基準価格とのずれから往復スワップ手数料・ブリッジ往復費・中継で読んだ実測ガスを引いた純益を出す。

## まねる相手（根拠）
notes/sources/nomipoyo.md（bridged-asset-lag 型：実在の稼ぎ手の記事）/ notes/earners/sonic-0x0c56d614.md（DEX Swap 送信者の実測利益）

## 試運転の結果
```
{"errors": 0, "opportunities": 1, "est_net_usd": 36.0907, "positive": 1, "pairs_checked": 7, "best": {"chain": "base", "symbol": "USDbC", "pair": "0x76334278e5ef5b440bc2a2ce05af9f5b65796a678ae9b632598e9439915b09b6", "dex": "uniswap", "price_usd": 1.455e-07, "ref_usd": 1.0, "deviation": -1.0, "liquidity_usd": 7276.13, "notional_usd": 36.38, "gas_usd": 0.0353, "net_usd": 36.0907}, "eth_usd": 1372.66, "home_gas_usd": 0.0338}

```

# ds_bridged_lag_dexscan（bridged-asset-lag 型の計測）

## 仮説
ブリッジで 1:1 に作られる資産（USDC.e / USDT.e / WETH.e / USDbC 等）の薄いプールは、本拠地の価格から遅れる・ずれる。ずれが往復スワップ手数料・ブリッジ往復費・ガス代を上回る瞬間がある。

## 測定方法
- Dexscreener の検索 API で `USDC.e` `USDT.e` `WETH.e` `USDbC` `ETH.e` のペアを集める。
- ETH をガスに使うチェーンだけに絞り、流動性 1,000 ドル以上のプールを見る。
- ステーブルは基準 1.00 ドル、WETH は DefiLlama の ETH 価格を基準にする。
- 1% 以上のずれだけを機会として数える。取引量はプール流動性の 0.5%（上限 50 ドル）。
- 費用は「片側スワップ 0.3%×2 + ブリッジ往復 0.1%」+「チェーン側ガス + Ethereum 側ガス」。ガスは中継の `eth_gasPrice` と ETH 価格で換算（1 スワップ 180,000 gas）。
- 純益 = |ずれ|×取引量 − 費用率×取引量 − ガス代。

## 結論の見込み
Ethereum 側ガスを含むため、小口では大半がマイナスになる見込み。ずれが 2〜5% を超えるプールが散発的にプラスになる。プラスが出た場合は、実際のブリッジ quote とプールの深さを少額で確認する次の段階に進む。

## 前後で比べる指標
- opportunities（1% 以上のずれの回数）
- positive（純益プラスの回数）
- est_net_usd（純益合計）
- pairs_checked（ブリッジ・シンボルとして検査したペア数）
- errors（API・ガス取得の失敗）
- best.net_usd（最大の推定純益）

変更前（新規のため 0）→ 変更後 24 時間の上記指標で判断する。実際のブリッジ送金・署名・取引送信はしない。

