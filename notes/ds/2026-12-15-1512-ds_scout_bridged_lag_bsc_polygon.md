# ds_scout_bridged_lag_bsc_polygon（DeepSeek 作り手、2026-12-15 15:12 JST、new_scout）

## なぜ
BSC と Polygon のブリッジ資産（Binance-Peg USDT/USDC/ETH/BTCB、PoS ブリッジ USDC.e/USDT/WETH/WBTC）の薄いプール（流動性 5,000〜300,000 ドル）が Ethereum 本拠地の価格から 1% 以上ずれている状態を 9 分ごとに探す。research レーンの Transfer(from=0x0) の mint ログ・V2/V3 の Swap ログ・その取引の receipt を読み、ずれたプールを Swap して receipt 上で純益プラスを繰り返す送信者を回数つきで earners に返す。

## まねる相手（根拠）
scout のため根拠ノートの代わりに why に調査対象イベント（mint の Transfer from 0x0、V2/V3 Swap、receipt）を記載。型の出典は notes/sources/nomipoyo.md（bridged-asset-lag、実在の稼ぎ手の記事）。同型 scout（ds_scout_bridged_lag_celo_gnosis / _fantom_avalanche / _ink_soneium / _linea / _mantle / _plasma / _scroll / _sonic / _unichain / _zksync）が未カバーの BSC と Polygon に広げる。

## 試運転の結果
```
{"errors": 2, "opportunities": 8, "est_net_usd": 0.0, "positive": 0, "est_net_usd_scope": "0\uff08earners \u306e\u63a8\u5b9a\u5229\u76ca\u306f earners[] \u306e\u307f\u3002\u5f53\u65b9\u306e\u53ce\u76ca\u3068\u3057\u3066\u8a08\u4e0a\u3057\u306a\u3044\uff09", "earners": [], "chains": {"bsc": {"chain": "bsc", "window_sec": 300, "gap_min": 0.01, "liq_min": 5000.0, "liq_max": 300000.0, "head_block": 139439532, "window_blocks": 400, "scale_to_24h": 288.0, "pairs_seen": 56, "lag_pool_count": 6, "top_ga

```

# ds_scout_bridged_lag_bsc_polygon（bridged-asset-lag 型の scout、2026-12-15）

## 仮説
- ブリッジで 1:1 に作られる資産（BSC の Binance-Peg USDT/USDC/ETH/BTCB、Polygon の PoS ブリッジ USDC.e/USDT/WETH/WBTC）は、薄いプールでは Ethereum 本拠地の価格から遅れる・ずれる（notes/sources/nomipoyo.md の型）。
- ずれたプールを繰り返し Swap して receipt 上でプラスを出している送信者が「実際に稼いでいる主体」で、notes/earners に載せれば次の単位（模倣）の根拠になる。同型 scout は celo/gnosis・fantom/avalanche・ink/soneium・linea・mantle・plasma・scroll・sonic・unichain・zksync にあり、BSC と Polygon は未カバーだった。

## 測定方法（9 分ごと・research レーン、X-QD-Caller で名乗る）
1. DefiLlama coins API（coins.llama.fi）で Ethereum 本拠地の価格（USDT/USDC/WETH/WBTC）を取得。
2. 各チェーンのブリッジ資産 4 種について Dexscreener（api.dexscreener.com/latest/dex/tokens/...）のペアを取得し、chainId 一致・流動性 5,000〜300,000 ドル・|プール価格/本拠地価格 − 1| >= 1% のプールを lag_pools に記録（1 チェーン最大 12 プール）。しきい値未満でも最大乖離（top_gap）は残す。
3. 中継 research レーンの eth_getLogs で (a) ブリッジ資産の mint（Transfer topic + from=0x0）、(b) lag_pools の V2/V3 Swap を直近 300 秒ぶん読む（窓は BSC 400 ブロック・Polygon 142 ブロック）。
4. Swap を含む取引を最大 8 件/チェーン取り、receipt と tx を取得。送信者のトークン正味（receipt 内 Transfer の増減）を、ブリッジ資産は本拠地価格、その他は DefiLlama + decimals() 実測で USD 評価し、送付ネイティブ（tx.value × native 価格）と実測ガス（gasUsed × effectiveGasPrice × native 価格）を引く。
5. 純益プラスの送信者を集計し、earners（chain/address/contract/method/count_24h/est_profit_usd_24h/gas_usd_avg/speed_race/evidence_tx）に上位 10 件を返す。窓（300 秒）の値 × 288 で 24 時間換算。

## 判定と注意
- est_net_usd と positive は 0 を返す（earners の推定利益を当方の収益に混ぜない。判定役の指示どおり earners[] のみに置く）。
- 外れ値（|純益| > 50 万ドル）は outliers として捨てる。価格・decimals が取れない取引は unpriced。
- BSC の block_sec は 0.75 秒、Polygon は 2.1 秒と仮定（実測とずれると 24 時間換算が倍半分ズレる。前後比較は同一仮定で行う）。
- Dexscreener のペア一覧は上位数件のみのことがあり、薄いプールを取りこぼす可能性がある。
- native 価格は DefiLlama（WBNB 0xbb4cdb9c… / WPOL 0x0d500b1d… のアドレス）→ Dexscreener の順にフォールバック。

## 結論の見込み
- 本物のラグ取りは「mint 直後に薄いプールで本拠地価格と逆方向に売買し、深いプール/別 DEX で戻す」形。receipt の送信者正味がプラスで count_window >= 2 のアドレスが出れば、u_earner_verify の検証に回せる。
- BSC/Polygon の主要ブリッジ資産の主要プールは深いので、1% 乖離は小さい DEX（Biswap 等）の薄いプールに偏る見込み。0 件が続く場合は GAP_MIN を 0.5% に下げる前に、top_gap の分布（state.max_gap_hist）で判断する。

## 前後で比べる指標
- 初回（0 人）→ 以後：earners の人数、count_window、est_profit_usd_24h、earner_profit_window_usd。
- チェーン別：lag_pool_count / pairs_seen / top_gap、state.max_gap_hist（直近 96 run の最大乖離）。
- 健全性：errors（< 5 を良し）、processed_txs / priced_txs / unpriced_txs / failed_txs / outliers、elapsed_sec（< 50 秒）。
- 悪い印：errors が 10 超え継続、priced_txs 0、lag_pool_count 0 が 24 時間、elapsed 50 秒超 → 判定役が止める材料にする。

