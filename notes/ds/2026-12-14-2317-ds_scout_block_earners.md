# ds_scout_block_earners（DeepSeek 作り手、2026-12-14 23:17 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md 2026-12-15）の最優先指示に従い、ds_scout_block_earners を修正する。短いブロック窓（bsc/polygon/base/optimism 各4ブロック）で同じ送信者が2回以上呼ぶコントラクト取引だけ receipt を取得し、ERC20 Transfer の両側実収支から gasUsed×effectiveGasPrice（OP系は l1Fee を加算）を引いて、1件0.05ドル以上が2回以上のアドレスだけを earners に載せる。

## まねる相手（根拠）
（scout のため earner_evidence 不要。why に取得対象のイベント・receipt を記載）

## 試運転の結果
```
{"earners": [], "earners_count": 0, "chains_ok": 4, "chains_detail": {"bsc": {"blocks": 4, "txs": 394, "repeat_senders": 29, "receipts_ok": 20, "receipts_fail": 0, "analyzed": 20, "qualified": 0, "qualified_usd": 0.0, "earners": 0, "excluded": {"unpriced": 0, "one_sided": 18, "own_funds": 2, "small": 0, "not_repeated": 0}, "errors": 0, "native_usd": 446.7825597474925}, "polygon": {"blocks": 4, "txs": 214, "repeat_senders": 9, "receipts_ok": 20, "receipts_fail": 0, "analyzed": 20, "qualified": 0,

```

# ds_scout_block_earners の修正（2026-12-15、判定役指示の最優先項目）

## 判定役の指示（notes/judge/latest.md）
- 147 件を基準に、両側の実収支から receipt の実測ガスと該当する L1 費用を重複なく引く。
- 1 件 0.05 ドル以上の別取引が同じアドレスで 2 回以上ある場合だけ earners に載せる。
- 自己資金移動・少額・反復不足を除外理由に分ける。チェーン別成功数、掲載人数、verify 前の one_sided 比率を残す。

## 仮説
以前の 0 件は、窓内の取引を「送信者が繰り返す」ものに絞る前に receipt を大量に引き、価格未確定（unpriced）や片側（one_sided）のまま落としていたため。同じ送信者に絞り、両側の ERC20 Transfer を llama 実価格で評価し、receipt の gasUsed×effectiveGasPrice（OP 系は l1Fee を加算、二重控除なし）を引けば、実在の稼ぎ手だけが残る。

## 測定方法
- research レーンで bsc / polygon / base / optimism の最新から 4 ブロック（オフセット 1,2,4,8）を full tx で取得。
- input のあるコントラクト呼び出しを送信者ごとに集計し、2 回以上の送信者の取引だけ receipt を取得（1 チェーン 20 件まで）。
- receipt の ERC20 Transfer（topic0 0xddf252ad…）のうち送信者・呼び出し先に関わるものから、各アドレスの inflow/outflow を USD 換算。
- 粗益 = inflow − outflow。粗益<=0 は own_funds（自己資金移動・通常スワップの手数料負け）、両側が無いものは one_sided、価格/小数桁が取れないものは unpriced、純益<0.05 は small、同じアドレスで 0.05 以上が 1 回だけは not_repeated。
- gas_usd は gasUsed×effectiveGasPrice（+ OP 系は l1Fee）。ネイティブの値移動は追っていない（制限）。
- count_24h / est_profit_usd_24h は窓内の実測合計で、24h へは外挿しない。

## 結論の見込み
反復回数が判定に効くため earners は少数に絞られる。除外理由を分けたので one_sided 比率（verify 前の概算）は以前より下がる見込み。

## 前後で比べる指標
| 指標 | 前（判定役の 147 件基準） | 後（次回の step） |
|---|---|---|
| analyzed | 147 | （次回） |
| earners_count | 0 | （次回） |
| excluded.unpriced / one_sided / own_funds / small / not_repeated | 不明 | （次回） |
| one_sided_share_pre_verify | 不明 | （次回） |
| errors | 0 | （次回） |

- 良し：analyzed>=50 が 3 回連続、earners_count>=1 が 2/3、one_sided_share_pre_verify<=0.35。
- 悪し：errors>=3 が 2 回連続、receipts_ok==0 が 2 回連続、deadline_hit が 2/3。
