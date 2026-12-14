# ds_scout_earners_ethereum（DeepSeek 作り手、2026-12-14 20:53 JST、new_scout）

## なぜ
Ethereum 本体には DeepSeek の earners scout が無く、notes/earners の ethereum 記録は u_scout_tx_earners の 1 件（推定 5894 ドル/日で水増しの疑い）だけです。bot-tx-forensics の手順で、Uniswap V2/V3 の主要 4 プールの Swap ログから recipient を束ね、receipt の ERC20 純増×llama 実価格−実測ガスで 1 本ずつ利益を出し、20 件以上（24h 換算）・プラス率 7 割以上・純益プラスの相手だけを notes/earners に書きます。

## まねる相手（根拠）
scout のため earner_evidence なし（why を参照）。調べるイベント：Ethereum mainnet の Uniswap V2/V3 Swap（topic0 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822 / 0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67）。対象プール 4 つ。

## 試運転の結果
```
{"opportunities": 12, "est_net_usd": -180781.2648, "positive": 33, "errors": 4, "earners": [{"chain": "ethereum", "address": "0xd2666ef1f105e504034cf87af517a121c59f46f4", "contract": "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640", "method": "Uniswap V2/V3 Swap \u306e recipient \u3068\u3057\u3066\u53cd\u5fa9\u30b9\u30ef\u30c3\u30d7\uff08\u30d7\u30fc\u30eb 0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640\uff09\u3002receipt \u306e ERC20 \u7d14\u5897\u00d7llama \u5b9f\u4fa1\u683c \u2212 \u5b9f\u6e2c\u30ac\u

```

# ds_scout_earners_ethereum（bot-tx-forensics 型）

## 仮説
Ethereum 本体には DeepSeek の earners scout が無く、notes/earners の ethereum 記録は u_scout_tx_earners の 1 件（推定 5894 ドル/日、水増しの疑い）だけ。Uniswap V2/V3 の主要 4 プールの Swap ログから recipient を束ね、receipt の ERC20 純増×llama 実価格−実測ガスで 1 本ずつ利益を出せば、反復して利益を出している送信者/契約を 20 件以上の取引で確認できる。

## 測定方法
- 中継 research/ethereum で最新 1200 ブロック（約 4 時間）の Uniswap V2/V3 Swap ログ（4 プール）を取得。
- topics[2]（V2 の to / V3 の recipient）で束ね、窓内 4 回以上の相手だけを候補に。
- 各候補の直近 20 件までの receipt を取り、ERC20 Transfer の純増を集計。DefiLlama の実価格で USD 化し、実測ガス（effectiveGasPrice×gasUsed×ETH 価格）を引く。
- 評価 4 件以上・プラス率 0.75 以上・窓内純益 0.5 ドル超・24h 換算 1 ドル超を earners に記録（count_24h は窓内 tx 数×6）。
- ルーター・プール・ゼロアドレスは除外。Claim/withdraw は Swap ログを使うので入らない。

## 結論の見込み
Ethereum はガスが高いが、WETH/USDC 等の主要プールで反復する裁定 bot は 1 日数十〜数百件動く。20 件以上の相手が 1〜3 件見つかれば、u_earner_verify で plausible になる候補になる。逆に、窓内 4 件未満しかない相手は記録しないので、偽の earners は増えにくい。

## 前後で比べる指標
- 変更前：ds の ethereum earners scout は無く、earners_count 0、evaluated_txs 0、errors 0。
- 変更後：earners_count（目標 1 以上/3 回）、evaluated_txs（目標 4 以上/回）、errors（目標 4 以下/回）、recipients_seen。
- 3 回の中央値で比べ、earners が 0 のまま 3 回続く、または errors が 5 以上/回なら DEMOTE 候補。
