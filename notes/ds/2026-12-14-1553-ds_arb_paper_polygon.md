# ds_arb_paper_polygon（DeepSeek 作り手、2026-12-14 15:53 JST、fix_unit）

## なぜ
メモリが164MB（下限200MB）なので新規は作れない。判定役の『DeepSeek への指示』2 にある ds_arb_paper_polygon の修正（固定0.45ドル・固定30万/45万ガスを実価格と QuoterV2 の実測 gasEstimate に置き換え、0.5 USDC の送信なし eth_call と race/detect_block を記録）を1つだけ行う。

## まねる相手（根拠）
notes/earners/polygon-0xc545fecc.md（polygon 0xbb2616bf… selector 0x8ff7337e、24h 400 回、speed_race=yes）と notes/earners/polygon-0x1e646119.md（0x1e646119… selector 0x6a761202、推定 15,163.77 ドル）。判定役ノートが照合を求める Polygon 0x80556d63 の証拠取引（u_scout_tx_earners 由来）と同じ『Polygon の DEX 同時点価格差を突く』手口の計測を、既存 ds_arb_paper_polygon で実値化する。

## 試運転の結果
```
{"opportunities": 2, "est_net_usd": 15.284118, "positive": 2, "errors": 0, "runs": 1, "quoters_ok": 8, "quoters_revert": 0, "small_eth_call_ok": 4, "small_eth_call_revert": 0, "unevaluated": 0, "suspect": 0, "gwei": 275.0, "pol_usd": 0.06239141233508848, "token_out_usd": {"0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270": 0.06239141233508848, "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619": 1484.234170112796}, "detect_block": 99017140, "detect_ts": 1797231230, "winner_block": null, "winner_tx_index": nu

```

# ds_arb_paper_polygon の修正（2026-12-14、判定役の指示 2）

## 仮説
Polygon の USDC/WPOL・USDC/WETH で、Uniswap V3（QuoterV2）と QuickSwap V2（router.getAmountsOut）の
100 USDC の見積もり差（USD 換算）が、実測ガス（QuoterV2 の gasEstimate × 2 脚 × eth_gasPrice × POL 実価格）
＋往復のスワップ手数料（V3 の fee tier + QuickSwap V2 0.3%）を上回る瞬間がある。
前版は固定 0.45 ドル・固定 30 万/45 万ガスで、実測値と分離できていなかった。

## 測定方法（送信なし・paper レーン）
- 中継 `http://127.0.0.1:8545/paper/polygon` に `X-QD-Caller: ds_arb_paper_polygon` で名乗る。
- 価格: `https://coins.llama.fi/prices/current/polygon:0x0d500b…,polygon:0x7ceb23…`（WPOL/WETH の実価格）。
- ガス: `QuoterV2.quoteExactInputSingle` の 4 番目の戻り値 gasEstimate（同一経路の実測見積もり）×2 脚、
  単価は `eth_gasPrice`（実測）×POL 実価格。取れなければ 0 に丸めず `gas_unpriced`（未評価）。
- 手数料: V3 の fee tier（500/3000/10000 のうち最良）× 100 USDC + QuickSwap V2 0.3% × 100 USDC。
- 健全性: 0.5 USDC で V3・V2 の見積もりを実行し（eth_call、送信なし）、成功・revert を数える。
- 速さ: こちらは送信しないので `race=unknown`、`detect_block` は検知時のブロック、`winner_block`/`winner_tx_index` は null。
  競合の勝敗は u_scout_tx_earners / u_earner_verify 側の観測と突き合わせる。

## 結論の見込み
Polygon の主要 2 ペアは流動性が厚く、100 USDC では価格差が手数料（0.35 ドル前後）を超えることは稀とみる。
したがって `positive` は 0 のまま、`opportunities` だけが増える公算が大きい。その場合この単位は
「取れない記録」として DISABLED 候補にする（RPC を食ってリターンが無いため）。
逆に `positive ≥ 1` かつ `small_eth_call_ok > 0` が出れば、同じ手口を 0.5〜5 USDC の小口で
1A（1 回の eth_call でプラス）に進める候補にする。

## 前後で比べる指標
| 指標 | 前 | 後（この修正） |
|---|---|---|
| 利益の出し方 | 固定 0.45 ドル | Quoter/router の実見積もり − ガス − 手数料 |
| ガス | 固定 30 万 / 45 万 | QuoterV2 gasEstimate × 2 脚、eth_gasPrice × POL 実価格 |
| 取れない値 | 0 に丸め | `unevaluated`（gas_unpriced / no_price / time_budget）に分離 |
| 速さ | 無し | detect_block / winner_block / winner_tx_index / race |
| 健全性 | 無し | 0.5 USDC の送信なし eth_call の成功・revert（small_eth_call_ok / revert） |

## 次に見る数字
`est_net_usd`・`positive`・`unevaluated` の内訳・`quoters_ok/quoters_revert`・`suspect`。
`unevaluated` が opportunities の半分を超えるなら、QuoterV2 のアドレスか fee tier の前提を疑い、
その時点でノートに「取れない」理由を残して停止提案する。

## 注意
本番の送信・署名・鍵・承認ファイルには一切触れない。速さ勝負の割り込み（サンドイッチ・フロントラン）はしない。

