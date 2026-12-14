# ds_scout_block_earners（DeepSeek 作り手、2026-12-14 22:53 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md 2026-12-14 22:30、DeepSeek(C)-2）が最優先で挙げた ds_scout_block_earners の修正。前処理でシステム取引・自己資金移動・片側だけの入金・価格不明・純益0以下を分離し、除外理由別件数とチェーン別の取得数を返すようにする。

## まねる相手（根拠）
scout の修正なので根拠は判定役の指示（notes/judge/latest.md の DeepSeek(C)-2）。Mantle の 0xdeaddeaddeaddeaddeaddeaddeaddeaddead0001 を含むシステム取引を識別し、純益0以下と片側だけの入金を earners に載せない。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0, "earners": [], "earners_count": 0, "repeat_hits": 0, "counts": {"system": 8, "reverted": 9, "one_sided": 114, "non_profit": 2, "unpriced": 14}, "chains_ok": 5, "txs_seen": 147, "elapsed_sec": 32.44}

```

# ds_scout_block_earners の修正（2026-12-14 22:52、判定役の指示）

## 仮説
2026-12-14 22:30 の判定役（notes/judge/latest.md、DeepSeek(C)-2）で、次の4点が指摘された。
- Mantle の 0xdeaddeaddeaddeaddeaddeaddeaddeaddead0001 を含むシステム取引が earners の候補に混ざっていた。
- 自己資金移動・片側だけの入金・価格不明の支払いが earners に入っていた。
- 純益0以下も earners に載っていた。
- 除外理由別の件数が残っていなかった。

前処理でこれらを分離し、除外理由を counts に積んで返せば、次回の u_earner_verify で one_sided が減る（P25 の one_sided 49/135）。

## 測定方法
- 5チェーン（mantle/base/bsc/arbitrum/optimism）の最新2ブロック、各ブロック最大20txを読む。
- eth_getBlockByNumber(full=True) → eth_getTransactionReceipt。
- Transfer ログ（topic0 0xddf2...）を送信者アドレスで集計し、
  llama.fi の価格と tokendecimals で USD 換算する（decimals 不明は unpriced）。
- 判定順：system → reverted → own_funds → unpriced → one_sided → non_profit → too_small(<0.05 USD)。
- earners は両側フロー・価格判明・純益>0.05 の送信者だけを、net 降順で上位10件。

## 前後で比べる指標
- earners_non_positive_share（修正前：大半 → 修正後：0）
- counts の内訳（system / one_sided / unpriced / own_funds / non_profit / too_small）
- chains_ok、txs_seen、errors、elapsed_sec
- repeat_hits（同じ chain+address が2回以上プラスで観測された数。0→1以上を待つ）

## 結論の見込み
- 修正前は観測10件・プラス0件だった。まず counts の内訳が出ることを確認する。
- システム取引は Mantle で counts.system > 0 として立つはず。
- 同じ送信者の繰り返しプラス（repeat_hits）が1以上出れば、u_earner_verify に回せる稼ぎ手の候補になる。
