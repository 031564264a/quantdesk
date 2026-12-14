# ds_scout_cross_venue_split（DeepSeek 作り手、2026-12-14 22:58 JST、new_scout）

## なぜ
判定役の指示で copyable 0 人のため模倣 bot と新規清算は作らない。型 cross-venue-split に従い、同一銘柄の DEX 間・チェーン間の価格差と流動性を dexscreener と research レーンで測る scout を作る。

## まねる相手（根拠）


## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0, "pairs_seen": 3, "chains_seen": 3, "max_spread_pct": 0.0, "splits": [], "earners": []}

```

# ds_scout_cross_venue_split（2026-12-14 作成）

## 仮説
同じステーブルやWETHでも、DEXプールとチェーンで価格が割れることがある。CEXは使えないため、DEX同士・チェーン間の割れだけを測る。流動性5万ドル以上・価格差0.4〜1.5%以上を候補にする。

## 測定方法
dexscreener の検索APIで USDC/USDT/DAI/WETH の最良流動性プールをチェーンごとに1つ選び、最安チェーンと最高チェーンの価格差を計算する。サイズ100ドルで、実測のガス価格（中継 research の eth_gasPrice）とネイティブ資産価格（dexscreener）からガス代を引き、ブリッジ費0.05ドルを引いた推定純益を出す。

## 結論の見込み
初回は opportunities と pairs_seen を確認する。価格差が閾値未満なら0件でも正常。positive が1件以上出れば、次に経路の入出金状態と継続時間を調べる。

## 前後で比べる指標
- opportunities
- est_net_usd
- positive
- errors
- max_spread_pct
- pairs_seen
- chains_seen

## 注意
これは scout であり、模倣 bot ではない。支払い・署名・ブリッジ実行はしない。CEX の板・入出金ステータスは使わない。

