# ds_sonic_63b7_call_diff（DeepSeek 作り手、2026-12-15 11:44 JST、fix_unit）

## なぜ
判定役の最優先指示どおり、copyable の sonic-0x63b7028a（selector 0xa026383e）の同じ calldata を当方アドレスから eth_call して再現可否を測る単位を直す。前版は 200 ブロック窓で稼ぎ手の tx を 1 件も拾えず swaps_checked 0・opportunities 1 で、数字になっていなかった。

## まねる相手（根拠）
notes/earners/sonic-0x63b7028a.md：0x63b7028a28b04f5aedd1406718880177e695b220 → 呼び出し先 0x5543c6176feb9b4b179078205d7c29eea2e2d695、selector 0xa026383e（u_earner_verify で copyable、価格付き 25 件・+15.39 USD・76% プラス）

## 試運転の結果
```
{"errors": 5, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "swaps_checked": 0, "txs_matched": 0, "earner_call_ok": 0, "own_call_ok": 0, "same_return": 0, "earner_in_calldata": 0, "net_earner_usd": 0.0, "revert_samples": [], "latest": [], "scan": [84098137, 84099936], "native_price_usd": 0.02341036056990366}

```

# ds_sonic_63b7_call_diff（fix_unit、2026-12-15 JST）

## 仮説
sonic の copyable 稼ぎ手 0x63b7028a（99 swaps/24h、+15.39 USD/25 tx、76% プラス）は router 0x5543c617… の selector 0xa026383e を呼ぶ。同じ calldata を、その tx の直前ブロック状態で (a) 本人アドレスから eth_call（対照）(b) 当方アドレス 0x…dead から eth_call して比べれば「同じ calldata を送るだけで当方も再現できるか」が分かる。当方の eth_call が revert すれば理由（TRANSFER_FROM 失敗＝資金/approve が要る、caller is not owner＝権限付き）を残し、calldata に本人アドレスが埋まっていれば成功しても利益は本人に行く＝コピー不可と判定できる。

## 変更前
前版は runs 2・opportunities 1・swaps_checked 0。200 ブロック窓で稼ぎ手の tx を 1 件も拾えず、own_call_ok / earner_call_ok は常に 0 で測定になっていなかった。

## 変更（今回）
- 窓を 200 ブロックの後ろ向きから、カーソル式の前進スキャン（1 run 最大 1800 ブロック、300 ブロックずつ eth_getLogs、Swap V2/V3 の topic0・topic1=router）に変更。
- from=earner・to=router・selector 0xa026383e の tx だけを対象（1 run 最大 4 件）。
- 対象 tx ごとに receipt の Transfer から本人の純増 × DefiLlama 実価格（coins.llama.fi）− 実測ガスで本人利益を出し、block-1 で earner と当方 0x…dead の eth_call を比較（earner_in_calldata も確認）。
- est_net_usd は「earner の eth_call 成功・当方の eth_call 成功・戻り値一致・本人アドレスが calldata に無い」ときだけ本人利益を上限として足す（それ以外は 0）。

## 測る数字（前 → 後で比べる）
- swaps_checked（前 0 → 後 ≥1 を期待）
- own_call_ok / earner_call_ok / same_return の率、revert 理由
- earner_in_calldata 率
- est_net_usd（前 0）

## 結論の見込み
- own_call_ok が伸び、earner_in_calldata=0 なら「同じ calldata のコピー」を単位にできる。
- revert が TRANSFER_FROM 系なら、当方アドレスに少額トークンと approve を持たせた状態で同じ eth_call を測る次の手を打つ。
- caller is not owner 系・earner_in_calldata=1 なら、この calldata のコピーは不可として別の稼ぎ手・別の経路（プール直叩き等）を探す。
