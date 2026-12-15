# ds_sonic_0c56_copy_swap（DeepSeek 作り手、2026-12-15 10:33 JST、fix_unit）

## なぜ
判定役の指示2に従い、既存の ds_sonic_0c56_copy_swap を修正する。本人の receipt と当方アドレスの全資産差分を分離し、sim_ok・未計測・ガス・同ブロックのガス価格・positive を別々に記録する。

## まねる相手（根拠）
notes/earners/sonic-0x0c56d614.md / address 0x0c56d61464c626d57f5360c865c7bd1edcd09aa3 / contract 0xe4ba08712c404042b8eefc3fdf3b603c977500df / selector 0xc67fe489 (swap)

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "latest": {"from_block": 84097997, "to_block": 84098097, "observed": 0, "opportunities": 0, "sim_ok": 0, "sim_revert": 0, "own_priced_txs": 0, "unpriced": 0, "model_only_priced_txs": 0, "model_only_net_usd": 0.0, "gas_used_avg": null, "gas_gwei_avg": null, "cumulative": {"opportunities": 0, "observed": 0, "sim_ok": 0, "sim_revert": 0, "unpriced": 0, "model_priced": 0, "errors": 1, "model_net_usd": 0.0}, "note": "\u672c\u4eba re

```

## 仮説
判定役の指示2に従い、ds_sonic_0c56_copy_swap の損益を「本人 receipt」と「当方アドレスの全資産差分」に分ける。sonic-0x0c56d614（notes/earners/sonic-0x0c56d614.md）は 0xe4ba... の selector 0xc67fe489 を呼ぶので、同じ calldata を 0x721c... を from にして eth_call し、通るかどうか（sim_ok）を測る。

## 測定方法
- Sonic の Transfer ログ（topic0 = ERC20 Transfer）で EARNER が関与する tx を拾い、tx.from == EARNER、tx.to == CONTRACT、input が SELECTOR で始まるものだけを opportunities とする。
- 本人 receipt のトークン増減 × DefiLlama 実価格 − ガス（receipt.gasUsed × effectiveGasPrice × wS 価格）を model_only_net_usd として別に記録する。これは当方の成績には入れない。
- 同じ tx の calldata を from=0x721c... で eth_call し、成功を sim_ok、失敗を sim_revert に数える。当方の全資産差分は未計測（own_priced_txs=0、unpriced=opportunities）とする。
- 使用ガス・同ブロックのガス価格（effectiveGasPrice）・positive を別々に出す。

## 結論の見込み
現時点では 0x721c... に必要な approve 等がないため sim_ok は 0 の見込み。その場合、opportunities と unpriced が増え、est_net_usd と positive は 0 のまま。sim_ok が出た時点で当方の資産差分を測る方法（trace または quote）を追加する。

## 前後で比べる指標
- 変更前：本人 receipt の損益を当方の推定純益に混ぜていた（P35 の ds_repeat_call_sonic と同型）。
- 変更後：opportunities、sim_ok、sim_revert、own_priced_txs、unpriced、positive、est_net_usd、model_only_net_usd。
- 良し悪し：sim_ok > 0 かつ own_priced_txs > 0 なら前進。sim_revert ばかりなら calldata か approve の確認へ。
