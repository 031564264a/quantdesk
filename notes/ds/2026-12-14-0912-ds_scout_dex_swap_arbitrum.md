# ds_scout_dex_swap_arbitrum（DeepSeek 作り手、2026-12-14 09:12 JST、fix_unit）

## なぜ
swap scout が WETH/USDC の増加だけを見て、普通の大口スワップを利益と誤認していた（arbitrum で合計 9,798 ドルの偽の利益）。判定役 Opus の指示どおり、全トークンの純増を要求する正しい計測に直す。

## まねる相手（根拠）
notes/earners/polygon-0xa6fff8c0.md（アトミック裁定の手口・0xa6fff8c0 の Uniswap v3 循環スワップ）を、偽の利益を除いて正しく測るための基礎にする。判定役 Opus notes/judge 08:20 の fix 指示（全トークン集計・WETH+USDC 純増−ガス>0 のみ・1,000ドル超は suspect）に従う。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "scanned": {"from": 533083615, "to": 533083622, "swap_logs": 0, "candidates": 0, "analyzed": 0, "skipped_other_token": 0, "suspect": 0, "hist_len_24h": 0}, "eth_usd": 1470.636102, "note": "est = \u5408\u4f53\u4e3b\u4f53(tx.from+tx.to) \u306e\u5168 ERC20 \u7d14\u5897\u3002WETH/USDC/USDT \u4ee5\u5916\u306b\u7d14\u5897\u6e1b\u304c\u3042\u308c\u3070 skipped_other_token\uff08\u666e\u901a\u306e\u30b9\u30ef\u30c3\u30d7\uf

```

# ds_scout_dex_swap_arbitrum の修正（2026-12-14）

## 仮説
これまでの swap scout は「WETH/USDC の増加」だけを足し、同じ取引で出ていった他のトークンを引いていなかった。そのため、他のトークンを USDC に替えただけの普通の大口スワップが「利益」に見え、arbitrum で 1 回 8,121 ドル・合計 9,798 ドルの偽の利益を出していた（notes/judge 08:20）。

## 測定方法（直した中身）
1. receipt の全ての ERC20 Transfer を、tx.from と tx.to（呼び出し先）を合わせた「合体主体」で集計し、トークンごとの純増減を出す。
2. WETH/USDC/USDT 以外のトークンに純増減が 1 つでもあれば `skipped_other_token` として除外（入れたものを全部出していない＝裁定でない）。
3. WETH+USDC+USDT の純増 − 実測ガス（gasUsed×effectiveGasPrice×ETH価格）> 0 の取引だけを利益とする。
4. 1 回 1,000 ドル超は `suspect` として earners に入れない。
5. race は同一ブロック・同一プールの swap のうち txIndex 最小を勝者とみなす近似（won/lost/unknown）。

## 結論の見込み
arbitrum の est_net_usd は 9,798 ドル → 大幅に減る（多くは 0、あっても数十ドル）。skipped_other_token が大半になり、earners の利益が現実的な値になるはず。

## 前後で比べる指標
- est_net_usd：9798.67 → （修正後）
- skipped_other_token：0 → （修正後）
- opportunities：3 → （修正後）
- suspect 件数：未計測 → （修正後）

## なぜ新しい scout でなく fix か
判定役 Opus（08:20）が「新しい scout を止め、swap scout の計測を直せ」と明示。偽の利益のまま scout を増やすと悪い数字が伝播するため、まず計測を正す。直したこの型を、確認後に他チェーン（base/optimism/polygon）へ広げる。
