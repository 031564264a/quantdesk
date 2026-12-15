# 失敗の理由コード（12-16 06:30 Opus、自己改善ループの是正）

単位（bots/*/unit.py）は step の戻り値に `fail_kind: {コード: 回数}` を入れる。runner が `totals.fail_by_kind` に足し、
tools/wiki_digest.py が型×チェーンで集計する（`status/calibration.json` の groups）。手元 LLM の後付けのラベルより、bot 自身が出す理由を正とする。

| 段階 | コード | 意味 |
|---|---|---|
| 機会 | no_opportunity | 条件に合う機会が無かった |
| 機会 | third_party_profit | 見えたのは他人の利益（探索の単位） |
| 試算 | sim_revert_swap | 換金が返済に足りない（SwapShort・Too little received） |
| 試算 | sim_revert_route | ルートが無い・プールが無い |
| 試算 | sim_revert_protocol | プロトコルが断った（健全・凍結・dust など） |
| 試算 | sim_negative | 試算は通ったがガス後マイナス |
| 競争 | race_lost | 先に取られた（同じブロック・前のブロック） |
| データ | price_unreliable | 価格が取れない・桁が合わない |
| データ | model_only | 片側だけの見積もり（実際の往復を試算していない） |
| RPC | rpc_denied / rpc_range / rpc_lag | 断られた・範囲の上限・遅れた提供元 |

## 昇格に使う数
- `sim_positive_step`（この回に、本番で送るのと同じ取引の eth_call がガス後プラスだった回数）→ runner が `totals.positive_verified` に足す。
- live-release の 1A は `positive_verified` が 1 以上のとき。`positive`（推定）だけでは候補にしない（12-15 の 92 単位がこれで、試算プラスは 0）。

## 見送り（NO-OP）
- 作り手の skip は失敗ではない。理由（カードに足りない情報）は cardfill の記録に残り、同じカードで 2 回 → blocked → 改善ループが探索側（市場の表・型）を直す。
- 同じ問題の直しが 2 回続けて数字を動かさなければ、3 回目は同じ直しをせず手を変える（原因を疑い直す・型ごと止める・オーナーに上げる）。
