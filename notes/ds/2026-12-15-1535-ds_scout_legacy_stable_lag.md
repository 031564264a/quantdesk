# ds_scout_legacy_stable_lag（DeepSeek 作り手、2026-12-15 15:35 JST、fix_unit）

## なぜ
ds_scout_legacy_stable_lag が notes/earners に負の推定利益の相手（optimism-0xf7463e73 の -7866 ドルなど 9 件）を「稼ぎ手」として書き出しており、探索利益の混入を起こしている。直近 300 ブロックの Uniswap V3 Swap と ERC20 Transfer を実際のガス価格・DefiLlama 実価格で再計算し、純増減がプラスの相手だけを返すように直す。

## まねる相手（根拠）
scout のため why に記載。調べるイベントは Uniswap V3 Swap（topic0 0xc42079f9...）と ERC20 Transfer（topic0 0xddf252ad...）。既存の notes/earners にある ds_scout_legacy_stable_lag の負の est_profit_usd_24h 9 件を修正する。

## 試運転の結果
```
{"opportunities": 3, "est_net_usd": 0.0657, "positive": 1, "errors": 2, "earners": [{"chain": "optimism", "address": "0x6dd356c7d90a17f26798d4b3219286c76156cd93", "contract": "0x261cfaa83e6bad1b2844336ef011a39c4159ce66", "method": "legacy-stable lag: \u65e7\u7248\u30b9\u30c6\u30fc\u30d6\u30eb\uff08USDC.e/USDbC\uff09\u3068 native USDC \u306e Uniswap V3 \u30d7\u30fc\u30eb\u306e Swap \u3067\u3001\u9001\u4fe1\u8005\u306e\u30b9\u30c6\u30fc\u30d6\u30eb\u7d14\u5897\u6e1b\u00d7$1 \u2212 \u9001\u4ed8\u30

```

# ds_scout_legacy_stable_lag の修正（2026-12-15）

## 仮説
notes/earners の ds_scout_legacy_stable_lag の記録は、推定利益が負の相手（例: optimism-0xf7463e73 -7866.85 ドル、optimism-0xb42833d6 -11.56 ドル など 9 件）を「earner」として書き出している。scout は稼いでいる主体を見つけるためのものなので、負の推定利益の相手を書くのは誤り。正の推定利益の相手だけを返すようにすれば、notes/earners の混入が消え、次の判定・まねる根拠が正しくなる。

## 測定方法
- 対象: optimism / polygon / base の Uniswap V3 プール（USDC.e/USDbC と native USDC）。プールは factory.getPool で手数料帯 100/500/3000/10000 を引く。
- 直近 300 ブロックの Swap ログ（topic0 0xc42079...）を取得し、トランザクションごとに送信者の ERC20 Transfer 純増減（両トークンとも $1）から、実測ガス（gasUsed × effectiveGasPrice × ネイティブ価格）と送付ネイティブ（tx.value × ネイティブ価格）を引く。
- アドレスごとに集計し、純増減がプラスの相手だけを earners に出す（上位 10 件）。負の相手は出さない。
- ネイティブ価格は DefiLlama（coins.llama.fi）の実価格。取れないときは 3000/0.5 ドルのフォールバック。

## 前後で比べる指標
- この scout が notes/earners に書く負の est_profit_usd_24h の件数: 前 9 → 後 0。
- 正の est_profit_usd_24h の件数: 前 0 → 後 1 以上。
- errors: 前 0 → 後 3 以下（チェーンごとのプール未発見・ログ取得失敗を errors に数える）。

## 結論の見込み
負の推定利益は出なくなる。正の相手が実際にいるかは不明だが、いれば拾える。もし正の相手が 0 件のままなら、この手口（legacy stable lag）には稼ぎ手がいないと判断し、次回以降は DISABLED を提案する。
