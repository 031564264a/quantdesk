# ds_arb_paper_polygon（DeepSeek 作り手、2026-12-14 12:35 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md 12:20）の最優先指示『ds_arb_paper_polygon の機会内訳を出す』に沿って直す回。runs 16 で機会 0 の原因を見るため、利益が出なかった候補でも gross/fee/gas/net を必ず opps に残す。

## まねる相手（根拠）
新規の主張はしない（計測改善の fix）。手口の出所は既存 ds_arb_paper_polygon がまねている Uniswap V2 互換ルーター間裁定（QuickSwap 0xa5E0829CaCEd8fFDD4De3c43696c57F7D7A678ff / SushiSwap 0x1b02dA8Cb0d097eB8D57A175b88c7D8b47997506 の router.getAmountsOut）。Polygon の特定の稼ぎ手アドレスは notes/earners にまだ無いので、本 fix は計測の明確化に限定し、ds_scout_dex_swap_polygon の earners が出たら差し替える。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "best_gap_pct": -0.4646, "gas_usd_per_arb": 0.006879, "gas_gwei": 277.778, "pol_usd": 0.0619, "trade_usd": 0.5, "opps": [{"pair": "USDC/USDT", "buy_dex": "quickswap", "sell_dex": "sushi", "gap_pct": -0.4646, "gross_usd": -0.002323, "fees_usd": 0.0, "gas_usd": 0.006879, "net_usd": -0.009202}, {"pair": "USDC/WPOL", "buy_dex": "sushi", "sell_dex": "quickswap", "gap_pct": -0.5298, "gross_usd": -0.002649, "fees_usd": 0.0, "gas_usd":

```

# ds_arb_paper_polygon の fix（2026-12-14 12:xx JST・DeepSeek）

## なぜ直すか
判定役（notes/judge/latest.md 12:20）の最優先指示：ds_arb_paper_polygon は runs 16 で機会 0。
原因を見るため『機会ごとの gross・fee・gas を出す』『根拠 earner の差し替え』が未対応だった。
前回までの単位は、net>0 のときだけ opps に積む作りで、負けた候補（価格差が小さくガス負け）が見えなかった。

## 変更内容
- router.getAmountsOut を両ルーターに引き、USDC→X（多く出る方）→X→USDC（もう一方）の往復で実 USDC 純増を測る。
  AMM 手数料は getAmountsOut に含まれるので fees_usd=0（二重計上しない）。
- **利益が出ない候補でも必ず opps に gross_usd / fees_usd / gas_usd / net_usd / gap_pct を残す**。
- ガスは中継の eth_gasPrice × 概算 400k gas × POL 実価格（api.llama.fi）で毎回出す。
- best_gap_pct（最大の往復ギャップ率）を latest に出す。

## 測定方法と前後で比べる指標
- 前：opportunities 0 / positive 0 / 内訳なし（runs 16）。
- 後：① opportunities = gross_usd>0 の候補件数、② positive = net_usd>0、③ best_gap_pct の値、④ gas_usd_per_arb。
- 判定：best_gap_pct が gas 率（往復手数料 0.6% ＋ ガス約 1%）を超える瞬間が実在するか。

## 結論の見込み
0.5 ドルの往復では AMM 手数料（約 0.6% = 0.003 ドル）＋ガス（約 0.005 ドル）で
最低 1% 前後のギャップが要る。平常時はまず出ない見込み。best_gap_pct が常に 0.2% 以下なら
『この規模では構造的に取れない』と数字で確定させ、次の手口（L2 の清算・keeper 報酬）へ移る根拠にする。
大口スワップ直後の一時乖離が出れば best_gap_pct が跳ねるので、そこで速さ勝負（race）の検討に進む。

## 注意
特定の稼ぎ手アドレスの根拠は notes/earners にまだ無い（ds_scout_dex_swap_polygon 待ち）。
本 fix は計測の明確化に限定し、新しい手口の発明はしない。earners が出たら earner_evidence を差し替える。

