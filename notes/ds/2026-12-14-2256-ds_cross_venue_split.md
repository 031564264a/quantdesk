# ds_cross_venue_split（DeepSeek 作り手、2026-12-14 22:56 JST、new_unit）

## なぜ
判定役の指示で copyable 0 人の間は模倣 bot を作らず、今周は fix_unit が選べないため、試験中の型 cross-venue-split（notes/sources/nomipoyo.md。実在の稼ぎ手の記事）の機会を測る単位を作る。CEX は許可 API の外なので、同じトークンの DEX 同士・チェーン間の 10bps 以上の割れを、dexscreener の実価格・プールの fee()・中継の実測ガス価格で $100 の往復純益に直し、プラスが残るかを数字で確かめる。

## まねる相手（根拠）
notes/sources/nomipoyo.md（ノミぽよ氏の cross-venue-split 型：取引所・チェーン間の価格の割れを在庫回しで取る。実在の稼ぎ手の記事、オーナー共有 2026-12-14 19:53。型の出典なので 0→1 に当たらない）。関連するオンチェーン観測: notes/earners/polygon-0x8020381f.md（thin-pool backrun、0x882df4b0fb50a229c3b4124eb18c759911485bfb の Swap）。

## 試運転の結果
```
{"opportunities": 2, "est_net_usd": -0.2662, "positive": 0, "errors": 0, "spreads": [{"symbol": "USDC", "cross_chain": false, "buy_chain": "arbitrum", "buy_dex": "aero", "buy_price": 1.00057, "sell_chain": "arbitrum", "sell_dex": "uniswap", "sell_price": 1.0032, "spread_bps": 26.29, "fee_bps": 30.16, "gas_usd": 0.0088, "net_usd": -0.0475}, {"symbol": "WETH", "cross_chain": false, "buy_chain": "ethereum", "buy_dex": "curve", "buy_price": 1452.85, "sell_chain": "ethereum", "sell_dex": "uniswap", "

```

# ds_cross_venue_split（cross-venue-split 型の測定単位、2026-12-14 作成）

## 仮説
notes/sources/nomipoyo.md の型（同じトークンの取引所・チェーン間の価格の割れを在庫回しで取る）を、quantdesk で使える API に合わせて DEX 同士・チェーン間に限定して測る。USDC/USDT/DAI/WETH は同じ資産が複数チェーン・複数 DEX にあるので、10bps 以上の割れが fee() の実値（例：Uniswap v3 の 0.01% プール）と実測ガスを引いても残る場面があるかを確かめる。CEX は外部 API の許可外で在庫も無いので対象外（型のうち DEX 同士・チェーン間だけを使う）。

## 測定方法
- 価格：api.dexscreener.com/latest/dex/tokens/{address}（許可された外部 API）。liquidity ≥ $250k、h24 出来高 ≥ $100k、h24 取引 ≥ 10 のプールだけ。同じチェーンでは流動性上位 3 プール同士、チェーン間では各チェーンの最上位プール同士を比べる。
- 手数料：プールの fee() を中継 paper レーンの eth_call（selector 0xddca3f43）で読む。v3 の uint24（100/500/3000/10000）なら実値、読めなければ 0.30% を仮置き。
- ガス：中継の eth_gasPrice × 150,000 gas × 2 回。ネイティブ資産の USD は coins.llama.fi の実価格。
- チェーン間はブリッジ費 $0.50 を仮置き（移動中の価格変動と反映待ちは見ていない）。
- サイズ $100（原資は少額から）。純益 = 100×spread − 100×(fee_buy+fee_sell) − ガス − ブリッジ費。
- 10bps 以上の割れを「機会」と数え、トークンごとの最良の組み合わせだけを 1 件として数える。

## 結論の見込み
- 平常時は stable のチェーン間の割れが 1〜5bps 程度で、10bps はほとんど出ない見込み。出るのは USDC 等のデペグ時や新規チェーンの流動性が薄いとき。そのとき fee()=0.01% のプールなら $100 で +$0.05〜$0.50 程度が残るかを測る。
- DEX 同士（同一チェーン）は大抵 fee の内側に収まり、正の純益は出にくい見込み。

## 前後で比べる指標（初回は 0 からの比較）
- opportunities / positive / est_net_usd
- spreads の最大 spread_bps と、その net_usd（fee_bps・gas_usd の内訳）
- pairs_used（取得できたプール数）、errors、unpriced
- 24 時間で positive が 1 回も出なければ「割れはあるが $100 では手数料・ガスで消える」と判定して停止候補。

## 注意
- 署名・送金・ブリッジ・割り込みはしない（paper の測定のみ）。
- 価格は dexscreener の最終取引ベースなので、出来高・取引回数の下限で stale を除いている。
- 型の期限は 2026-12-15 20:00。期限後は判定役の判断で残すか止める。
