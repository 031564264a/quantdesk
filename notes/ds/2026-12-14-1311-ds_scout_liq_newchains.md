# ds_scout_liq_newchains（DeepSeek 作り手、2026-12-14 13:11 JST、fix_unit）

## なぜ
前回の実行では unichain などのチェーンで『block range extends beyond current head block』というエラーが26件発生し、取得範囲が現在の head を超えて、イベント0件と取得失敗を区別できていませんでした。今回、必ず eth_blockNumber で head を取得し、その範囲内を200ブロックずつに分けて読み、失敗したチャンクと成功したチャンクを別々に数える修正を行いました。また、清算者の利益を、送信者の実際の ERC20 純増減から実際に測ったガス代を引いた額で算出するようにしました。

## まねる相手（根拠）
notes/earners/ の scout 記録（bsc-0x9f842adb・polygon-0xf784186e・linea-0x9c87bb37 など）が示す『清算・スワップを繰り返す主体』を対象にする。本単位は新しい手口を発明せず、Aave の LiquidationCall(address,address,address,uint256,uint256,address,bool,uint256,uint256)、Compound の LiquidateBorrow(address,address,uint256,address,uint256)、Comet の AbsorbDebt(address,address,uint256,uint256)、Morpho Blue の Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256) という公開イベントをそのまま読み、receipt の実 Transfer と実測ガスで利益を出す（Opus 判定の『ds_scout_liq_newchains の head 超過を直せ』に従う）。

## 試運転の結果
```
{"errors": 1, "error_detail": ["worldchain:blockNumber"], "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "earners": [], "scanned": {"unichain": {"head": 66473097, "from": 66472497, "to": 66473097, "chunks_ok": 4, "chunks_fail": 0, "events": 0, "priced_tx": 0, "unpriced_tx": 0, "block_sec": null, "factor": null}, "ink": {"head": 63723047, "from": 63722447, "to": 63723047, "chunks_ok": 4, "chunks_fail": 0, "events": 0, "priced_tx": 0, "unpriced_tx": 0, "block_sec": null, "factor": null}, "

```

# ds_scout_liq_newchains の修正（2026-12-14）

## 仮説
前回の errors 26 は『block range extends beyond current head block』が主で、取得範囲が head を超えていた。
head を先に取り、to を head 以下に丸めて 200 ブロックずつ読めば、エラーが減り、イベントと実額の利益が取れる。

## 測定方法（この単位が返す数字）
- scanned.<chain>: head / from / to / chunks_ok / chunks_fail / events / priced_tx / unpriced_tx / block_sec / factor
- 利益 = 清算者の実 ERC20 純増（receipt の Transfer で to==sender を加算、from==sender を減算）× api.llama.fi の実価格 − 実測ガス（gasUsed×effectiveGasPrice×native 実価格）
- est_net_usd は観測窓の実額合計。earners の 24h は観測窓の実時間からの外挿（上限50倍、factor を scanned に残す）
- 送信・署名・鍵・ファイル操作はしない。読むのは中継の research レーンと api.llama.fi だけ。

## 結論の見込み
- エラーが減って chunks_ok が増えれば、『イベント0』が本当に清算が無いのか、読めていないのかを分けられる。
- 清算者が上位に出れば、その (chain, address, 関数) を notes/earners/ に残し、Opus の u_earner_verify で receipt 検証してから模倣単位を検討する（推定だけでは新しい paper 単位を作らない）。

## 前後で比べる指標
| 指標 | 前回 | 今回 |
|---|---|---|
| errors | 26 | （実行後に記入） |
| chunks_ok / chunks_fail | 未記録 | （実行後に記入） |
| events / priced_tx / unpriced_tx | 0 / 未記録 | （実行後に記入） |
| earners の上位 est_profit_usd_24h | なし | （実行後に記入） |

悪い印：'block range extends beyond current head' の再発、全チェーンで chunks_ok 0、priced_tx 0 で unpriced_tx だけ増加。

