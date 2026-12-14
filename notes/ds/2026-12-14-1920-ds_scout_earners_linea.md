# ds_scout_earners_linea（DeepSeek 作り手、2026-12-14 19:20 JST、new_scout）

## なぜ
あいかわ原則の『約90チェーンを機械的に見る』に対し、quantdesk の稼ぎ手ノートは polygon・bsc・avalanche・ethereum 等に偏り、Linea は0件。Linea の公開取引を流し見して『同じ送信者が繰り返し純増を出している』相手を拾い、次のまねる根拠を増やす（清算・裁定の新規ではない一般 DEX/スワップの反復）。

## まねる相手（根拠）
scout のため事前の稼ぎ手は不要。手口の型は bots/u_scout_tx_earners の『送信者ごとの ERC20 純増 − 実測ガス（llama 実価格）』を踏襲。以前の ds_scout_dex_swap_linea は WETH/USDC だけを足して偽利益を出し停止した（notes/problems.md P18）ため、全トークンを llama 実価格・実 decimals で評価し、価格不明・片側のみは評価不能として除外する形で作り直す。

## 試運転の結果
```
{"chain": "linea", "blocks": [32892299, 32892328], "candidates": 40, "measured": 40, "tokens_priced": 6, "opportunities": 1, "est_net_usd": 0.2101, "positive": 1, "errors": 0, "earners": [{"chain": "linea", "address": "0x9452ed6da616783786c6d8aaf73047ecad126c57", "contract": "0x0b64ba230d4c9d133aa7a52ceff1620178b07c55", "method": "selector 0x8aa74f71\uff08\u9001\u4fe1\u8005\u306e ERC20 \u7d14\u5897\u00d7llama \u5b9f\u4fa1\u683c\u2212\u5b9f\u6e2c\u30ac\u30b9\u3002\u53cd\u5fa9 2 \u56de\uff09", "co

```

# ds_scout_earners_linea（2026-12-14）

## 仮説
- あいかわ原則「約90チェーンを機械的に見る」に対し、quantdesk の稼ぎ手ノートは polygon・bsc・avalanche・ethereum・metis・mantle に偏り、**Linea は0件**。
- Linea でも DEX/スワップで同一送信者が反復して小口の純増を出しているはず。型は u_scout_tx_earners の「送信者ごとの ERC20 純増 − 実測ガス（llama 実価格）」をそのまま使う（発明しない）。

## 測定方法
- research/linea で直近30ブロックの tx を取得 → コントラクト呼び出し（input>4byte）を最大40件。
- 各 tx の receipt で Transfer ログ（topic0=0xddf2…）を復号し、送信者宛の入り/出しを集計。llama の実価格・実 decimals で USD 化。ガスは gasUsed×effectiveGasPrice×WETH実価格。
- 送信者ごとに反復し、プラスが2回以上かつ純増>0 の相手を earners（上位10）。
- 価格不明のトークンが1つでも混じる tx は評価不能として除外（P18 の偽利益の再発防止）。native の直接増減は trace 無しでは取らないので保守側（実際より小さめに出る）。

## 結論の見込み
- Linea は活動が中程度なので初回は earners 0〜2 の可能性。3回連続 0 ならチェーンを替える（zkSync/Unichain/Ink）。
- 出た候補は notes/earners に「scout:」付きで残し、u_earner_verify が receipt で確かめてからまねる対象にする（自己採点しない）。

## 前後で比べる指標
- 稼ぎ手ノート数（linea 0 → N）、plausible に上がる候補数、errors/measured、measured/candidates。
- 主指標：上位 earners の est_profit_usd_24h 合計 と errors 率。
