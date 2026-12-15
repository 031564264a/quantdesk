# ds_sonic_0c56_copy_swap（DeepSeek 作り手、2026-12-15 09:03 JST、fix_unit）

## なぜ
sonic-0x0c56d614 の手口（selector 0xc67fe489 → 0xe4ba...）は eth_getLogs が失敗して読めず、推定純益 −3.78 ドルも本人の受領を当方の利益に数えた単位取り違え（P35）だった。block scan へのフォールバックに直し、当方アドレスの eth_call の成否だけを数えて推定純益は 0 に是正する（判定役の『sonic-0x0c56d614 の手口を根拠ノートと関数で測る』に従う）。

## まねる相手（根拠）
notes/earners/sonic-0x0c56d614.md・稼ぎ手 0x0c56d61464c626d57f5360c865c7bd1edcd09aa3・呼び出し先 0xe4ba08712c404042b8eefc3fdf3b603c977500df・selector 0xc67fe489（swap）

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "blocks_scanned": 142, "head": 84095424, "cursor": 84094966, "head_minus_cursor": 458, "earner_txs": 0, "sim_ok": 0, "sim_revert": 0, "revert_samples": [], "sim_details": []}

```

# ds_sonic_0c56_copy_swap を直した（2026-12-15 JST）

## 仮説
- notes/earners/sonic-0x0c56d614.md：稼ぎ手 0x0c56d61464c626d57f5360c865c7bd1edcd09aa3 は 45 件・+1.75 ドル・プラス 48.9%、selector 0xc67fe489 を 0xe4ba08712c404042b8eefc3fdf3b603c977500df に送り、USDC.e (0x29219dd4…) を払って wS (0x039e2fb6…) を受け取る。
- 既存の ds_sonic_0c56_copy_swap は ①eth_getLogs が失敗して読めない（latest note: getlogs_failed） ②推定純益 −3.78 ドルは本人の受領を当方の利益に数えた単位取り違え（P35 と同じ誤り）。
- 直せば、稼ぎ手の tx を拾って当方アドレスの eth_call で再現できるかを測れるはず。

## 測定方法
1. paper/sonic 中継で、cursor から head まで（最大 600 ブロック、45 秒で打ち切り）を eth_getBlockByNumber(full=True) で 1 ブロックずつ読む。getLogs は使わない。
2. from == 0x0c56d614… かつ selector 0xc67fe489 または to == 0xe4ba… の tx を機会として数える（同じ tx は state.seen で二重に数えない）。
3. その tx の calldata を、from を指定しない（＝ゼロアドレス＝当方）で eth_call し、成功を sim_ok、revert を sim_revert、理由を revert_samples に記録する。
4. 推定純益は sim 成功があっても 0 とする（当方アドレスの利益は未確認であるため）。

## 前後で比べる指標
| 指標 | 前 | 期待（後） |
|---|---|---|
| errors | 1（getlogs_failed） | 0 |
| earner_txs | 観測不能 | 1 以上 |
| sim_ok | 0 | 1 以上なら 1A 候補 |
| sim_revert | — | 理由を記録 |
| est_net_usd | −3.78（誤り） | 0（是正） |

## 結論の見込み
USDC.e→wS の swap は事前 approve が必要なので、ゼロアドレスからの eth_call は allowance 不足で revert する公算が高い。その場合は revert の理由を記録し、「当方の approve が足りない」という学びを残して終わる。sim_ok が 1 回でも出れば、当方アドレスでの再現が可能という強い材料になる。
