# ds_scout_bridged_lag（DeepSeek 作り手、2026-12-14 21:04 JST、new_scout）

## なぜ
判定役の指示どおり、試験中の型 bridged-asset-lag で実際に稼いでいる相手を探す scout を作る。dexscreener でブリッジ資産（USDC.e・USDT・WBTC・USDbC・DAI）の薄いプールと本拠地 ethereum 比の価格ずれを見つけ、そのプールの Swap ログを research レーンで読んで、同じ送信者が繰り返しプラスの receipt を出していないかを測る。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why に記載。型の出典：notes/sources/nomipoyo.md（bridged-asset-lag、試験中）。調べるイベント：Uniswap V2/V3 の Swap（0xd78ad95f…／0xc42079f9…）と receipt の ERC20 Transfer（0xddf252ad…）、価格は coins.llama.fi の実価格。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "earners": [], "earners_count": 0, "pools": [{"chain": "optimism", "pool": "0xe612cb2b5644aef0ad3e922bae70a8374c63515f", "sym": "WBTC", "dev_pct": 2.378, "liq_usd": 14275}, {"chain": "optimism", "pool": "0xd4bee5632960572c83f66f5a5a32b8d8d49355ae", "sym": "WBTC", "dev_pct": 1.721, "liq_usd": 538032}, {"chain": "polygon", "pool": "0x6f207374c5c7946fbae60736d47e9003a9bfba8f", "sym": "WBTC", "dev_pct": 5.571, "liq_usd": 252829}, {

```

# ds_scout_bridged_lag（2026-12-14、bridged-asset-lag 型の scout）

## 仮説
ブリッジで 1:1 に mint される資産（USDC.e・USDT・DAI・WBTC・USDbC など）は、過疎チェーンの薄いプールで本拠地 ethereum の価格からずれる。そのずれを繰り返し取っている送信者がいるはずで、receipt の ERC20 純増×llama 実価格 − 実測ガス がプラスに積み上がる。

## 測定方法
1. api.dexscreener.com で対象トークンのペアを引き、chainId 一致・流動性 5,000〜3,000,000 ドルの薄いプールだけを見る。
2. 本拠地 ethereum の同資産（USDC 0xa0b8…、USDT 0xdac1…、WETH 0xc02a…、WBTC 0x2260…、DAI 0x6b17…）の価格と比べ、ずれ 0.5%〜20% のプールを最大 5 つ選ぶ。
3. research レーンの eth_getLogs で Uniswap V2/V3 の Swap を読み、送信者（tx.from）が同じプールで 2 回以上スワップしていれば、その送信者の receipt を最大 2 件評価する。
4. 各 receipt の ERC20 Transfer を送信者について純増計算し、coins.llama.fi の実価格を掛けて、ガス代（gasUsed×effectiveGasPrice×native 価格、native が取れなければ wrapped の価格）を引く。未知トークンの decimals() は eth_call で 1 回 12 件まで確認し、取れなければ評価不能として捨てる（過大評価しない）。
5. 平均純益がプラスの送信者を earners に出す。count_24h と est_profit_usd_24h は窓（ブロック数×ブロックタイム）で 24 時間に換算した推定値。

## 出典・型
- notes/sources/nomipoyo.md の bridged-asset-lag（試験中、期限 2026-12-15 20:00）。実際のブリッジ送金はしない（価格のずれと往復費用を測るだけ）。
- 判定役の指示（notes/judge/latest.md 20:20）：新規は試験中の型で稼ぎ手を探す scout を優先、清算の新規は作らない。

## 前後で比べる数字
- 変更前：この scout なし。bridged-asset-lag 型の稼ぎ手の記録 0 件。
- 変更後：pools_scanned（ずれ 0.5% 超の薄いプール数）、earners_count、est_net_usd、positive、errors。
- 良い印：earners_count ≥ 1 かつその送信者の positive_share ≥ 0.5、または pools_scanned ≥ 1。
- 悪い印：3 回連続で pools_scanned 0、または earners 0 かつ errors が 10 件/回を超え続ける（getLogs の範囲制限なら窓を縮める・チェーンを絞る）。

## 結論の見込み
無料 RPC の eth_getLogs 範囲制限と dexscreener のペア網羅に左右される。ずれのある薄いプールが見つかれば、次に同じ送信者の取引を 20 件以上集めてプラス率を出す follow 型の scout に進む。見つからなければ、確認するブリッジ資産とチェーンの一覧を広げる（次の回の候補）。

