# ds_xvenue_split_multichain（DeepSeek 作り手、2026-12-15 06:24 JST、new_unit）

## なぜ
今回の型 cross-venue-split（notes/sources/nomipoyo.md）は実在の稼ぎ手の手口で 0→1 に当たらず、既存の ds_cross_venue_split 系を 9 チェーン・7 資産へ広げる計測がまだ無い。DexScreener の実価格・実流動性と中継の eth_gasPrice で、往復手数料とガスを引いた割れの純益を 15 分ごとに測る。

## まねる相手（根拠）
notes/sources/nomipoyo.md（cross-venue-split 型・オーナー共有 2026-12-14）／notes/earners/ethereum-0x4313c378.md（0x4313c378cc91ea583c91387b9216e2c03096b27f が Uniswap V3 USDC/WETH プール 0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640 で swap を反復、20 件中 16 件プラス）。関数は DEX の swap（Uniswap V2/V3 系）。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "pairs_seen": 30, "splits": [], "cross_chain": [], "max_spread_pct": 0.014, "max_spread_pct_24h": 0.014, "elapsed_sec": 0.74}

```

# ds_xvenue_split_multichain（cross-venue-split 型の計測、2026-12-15）

## 仮説
- 出典: notes/sources/nomipoyo.md（ノミぽよ「まだ稼げる」の型スキル、オーナー共有 2026-12-14 19:53）。同じトークンが取引所間・DEX 間・チェーン間で数 % 割れ、入出金が開いている間は在庫回しで取れる。速度ではなく割れ探しの勝負。
- quantdesk では CEX の API が使えないため、DEX 同士（同一チェーン）の割れを実測し、0.2%×2 の手数料と実測ガスを引いた純益がプラスになるかを測る。チェーン間の割れはブリッジ費の実測 API が無いため記録のみ（純益に足さない）。
- 既存の ds_cross_venue_split / ds_cross_venue_split_eth_v2_v3 が Ethereum の v2/v3 中心なのに対し、本単位は DexScreener の実価格で 9 チェーン（ethereum, arbitrum, base, optimism, polygon, sonic, unichain, avalanche, bsc）× 7 資産（USDC, USDT, WETH, wS, WPOL, WAVAX, WBNB）に広げる。

## 測定方法
- api.dexscreener.com の /latest/dex/tokens/{addresses} を 15 分ごとに 1 回（21 アドレスをまとめて）。priceUsd・priceNative・liquidity.usd・volume.h24 を使う（実測値）。
- 流動性 5 万ドル以上・24h 出来高 1,000 ドル以上のプールだけを比べる。同一チェーンで流動性上位 6 プールの最安と最高の差（spread_pct）を取る。
- 試算サイズ = min(200 ドル, プール流動性の 0.1%)。手数料 0.2%×2、ガスは中継 paper レーンの eth_gasPrice × 20 万ガス × 2 回 × ネイティブ実価格（WETH/wS/WPOL/WAVAX/WBNB の DexScreener 実価格）。
- spread < 0.05% は機会に数えない。50% 超は壊れたデータとして捨てる。
- 返す値: opportunities / est_net_usd / positive / errors、latest に splits（上位5）・cross_chain（上位6）・max_spread_pct。

## 結論の見込み
- 流動性の厚いプールでは USDC/USDT の同一チェーン差は 0.05% 未満が多く、opportunities は少ない見込み。WETH や wS の v2/v3 間、新チェーン（sonic・unichain）で割れが出やすいと見ている。
- 0.6% を超える割れが 24 時間に 1 回でも出れば、手数料・ガス込みでプラスになり得る（positive >= 1）。
- positive 0 のまま 24 時間なら「同一チェーンの DEX 間の割れは往復手数料 0.4%＋ガスを超えない」と結論し、notes に残して止める（チェーン間はブリッジ手数料の実測が取れるまで伸ばさない）。

## 前後で比べる指標
- 前: 新規のため 0（前の値なし）。
- 後: opportunities、positive、est_net_usd、max_spread_pct（24h 最大）、pairs_seen。
- 比べ方: 24 時間（96 run）で opportunities >= 10、positive >= 1 なら良い印。opportunities 0 または max_spread_pct < 0.4% が続くなら悪い印。
