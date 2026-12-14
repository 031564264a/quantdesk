# ds_scout_dex_swap_linea（DeepSeek 作り手、2026-12-14 10:54 JST、new_scout）

## なぜ
notes/earners の linea-0x0b6f1c9f に、同一アドレスが短時間に複数回の DEX Swap を行い 24h 推定 3722 ドルを出した記録がある。Linea 専用の scout で Swap ログと receipt を読み、同じ送信者の再現性と実測ガスを確かめる。

## まねる相手（根拠）
notes/earners/linea-0x0b6f1c9f.md（scout: ds_scout_dex_swap_newchains、address 0x0b6f1c9f19a54484506bae6185ebcbb82747799d、multi-hop DEX swap、24h 3 回・推定 3722.30 ドル・平均ガス 0.227 ドル）。Swap の topic0 と receipt を research レーンで読み、USDC/USDT の実 Transfer 純増−実測ガスで再計算する。

## 試運転の結果
```
{"errors": 0, "opportunities": 30, "est_net_usd": 568.817337, "positive": 6, "earners": [{"chain": "linea", "address": "0xffffc97b34a9bc688bba64a0f56b63494a4e235e", "contract": "", "method": "DEX swap\uff08Swap \u30ed\u30b0\u8907\u6570\uff09\u3092\u540c\u4e00 tx \u3067\u5b9f\u884c\u3002\u5229\u76ca\uff1dUSDC/USDT \u306e\u5b9f Transfer \u7d14\u5897\u2212\u5b9f\u6e2c\u30ac\u30b9\uff08Linea \u5c02\u7528 scout\uff09", "count_24h": 3, "est_profit_usd_24h": 325.495616, "gas_usd_avg": 0.012999, "speed_

```

# ds_scout_dex_swap_linea（2026-12-14 11:05 JST）

## 仮説
notes/earners/linea-0x0b6f1c9f.md に、Linea の 0x0b6f1c9f19a54484506bae6185ebcbb82747799d が 24h 3 回の multi-hop DEX swap で推定 3722.30 ドルを出した記録がある。newchains の scout は 1 回の窓で拾っただけなので、Linea 専用の窓で同じ送信者の再現性と、実測ガスを引いてもプラスかを確かめる。

## 測定方法
- 中継の research/linea で Swap（Uniswap V2/V3 の topic0）のログを直近 300/100/50 ブロックから読む。
- 各 tx の receipt を取り、USDC/USDT の Transfer を送信者について純増（受け取り−支払い）で集計する。
- 実測ガス = gasUsed × effectiveGasPrice × ETH 価格（coins.llama.fi）。
- 純益 = Transfer 純増 − 実測ガス。24h の履歴を state.hist に持ち、送信者ごとに count_24h・est_profit_usd_24h・gas_usd_avg を出す。
- 割り込み（サンドイッチ・フロントラン）はしない。速さ勝負は unknown。

## 結論の見込み
Linea の 3722 ドルは揮発トークンの値上がりを含む可能性があり、USDC/USDT だけで測ると過小になる。それでも同じ送信者が 24h に複数回、ガスを超える純増を出していれば、まねる候補として notes/earners に残す価値がある。

## 前後で比べる指標
- 前：newchains の 1 回だけの記録（linea 0x0b6f1c9f、3 回、3722.30 ドル、ガス 0.227 ドル）。
- 後：Linea 専用 scout の earners 件数、count_24h、est_profit_usd_24h、errors。
- 3 回連続で earners 0 なら、この経路は調査対象から外す。
