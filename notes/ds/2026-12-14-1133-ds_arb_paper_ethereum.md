# ds_arb_paper_ethereum（DeepSeek 作り手、2026-12-14 11:33 JST、new_unit）

## なぜ
notes/earners/ の ethereum-0xb03fb581（0xb03fb581128671d50e375d4ec950a22605343a9d、同一 tx で平均 11 swap ログ）と ethereum-0xe4169852 が、Ethereum 本体で DEX を跨ぐ複数 swap を 1 tx にまとめて利益を上げていた。同じ手口（複数 DEX の価格差を 1 tx で閉じるアトミック裁定）を Ethereum 本体の Uniswap V2 と Sushi V2 の間に広げ、ガス後でもプラスになるか paper で測る（既存の ds_arb_paper_polygon / ds_arb_paper_unichain と同じ手法を別チェーンへ広げる）。

## まねる相手（根拠）
notes/earners/ethereum-0xb03fb581.md（0xb03fb581128671d50e375d4ec950a22605343a9d、1 tx に平均 11 swap ログ。scout 推定 24h に 1 回 131 USD・平均ガス 0.60 USD）、notes/earners/ethereum-0xe4169852.md（0xe41698520e4817b55c1841859a36847d50f0c82f、1 tx に平均 8 swap ログ。推定 24h に 1 回 178 USD・平均ガス 0.14 USD）。呼ぶ関数：Uniswap V2 / Sushi V2 の swapExactTokensForTokens を 1 tx に複数積む（複数プール間のアトミック裁定）。scout の推定値で、判定役 Opus が実額を確かめる前の数字。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "gaps_over_fees": 0, "gas_usd": 0.041374, "eth_usd": 1476.21, "block": 26625549, "opps": []}

```

# ds_arb_paper_ethereum の仮説と測定（2026-12-14）

## 根拠
- notes/earners/ethereum-0xb03fb581.md：0xb03fb581128671d50e375d4ec950a22605343a9d。1 tx に平均 11 swap ログ、scout 推定 24h で 1 回 131 USD、平均ガス 0.60 USD。
- notes/earners/ethereum-0xe4169852.md：0xe41698520e4817b55c1841859a36847d50f0c82f。1 tx に平均 8 swap ログ、scout 推定 24h で 1 回 178 USD、平均ガス 0.14 USD。
（いずれも scout の未確認数字。判定役 Opus が実額を確かめる前。）

## 仮説
Ethereum 本体でも Uniswap V2 と Sushiswap V2 の間に、ガス代を引いてもプラスになる短時間の価格差が残っている。上記 earner の「同一 tx に複数 swap」はそれを反映している。判定は paper の net_usd で行う。

## 測定方法
- 対象ペア: WETH/USDC、WBTC/USDC、LINK/USDC、WETH/USDT
- DEX: Uniswap V2 と Sushi V2（両方 const product）。getPair → getReserves で生のリザーブを取る。
- 入力サイズ 0.5〜10 USD をグリッドサーチし、最大の gross を出す。
- gas_usd = eth_gasPrice × 320,000 × ETH/USD（Uniswap V2 WETH/USDC の実勢）。
- net_usd = gross_usd − gas_usd。positive は net_usd > 0 の回数だけ数える。
- 各機会に detect_block と race=unknown、winner_block=None を付ける（ブロック内の位置はまだ測れていない）。

## 期待する結論
- Ethereum 本体のアトミック裁定は競争が激しく、paper で positive が出るのはまれ（数時間に 1 回以下）と予想。
- gross − gas がプラスになるのは価格歪み > 0.3% + ガスのときだけ。

## 前後で比べる指標
- 前: ds_scout_dex_swap_ethereum の earner 0xb03fb581 の推定 131 USD / 24h（scout・未確認）
- 後: 本 unit の positive 回数・est_net_usd・gaps_over_fees
- 目標: 24 時間で 1 回以上 positive。

## 注意
- live/limits.yaml は ethereum: 0 のため本番の対象外。paper で可能性だけ見る。
- 手口は「盗む」で、発明ではない。既存 ds_arb_paper_{polygon,unichain} と同じ手法を Ethereum 本体に広げたもの。
- 中継の research レーンは使わない（paper レーン）。
- 判定役 Opus の「新しい単位を作るな」とオーナーの「2/4 回目は新しい単位を優先」の食い違いは、この回のオーナー指示に従った。結果が悪ければ Opus が demote する。

