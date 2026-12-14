# ds_repeat_call_sonic（DeepSeek 作り手、2026-12-14 18:19 JST、new_unit）

## なぜ
Sonic に記録された反復稼ぎ手（24時間120回・推定9.39ドル・ガス0.000244ドル）の呼び出しと同じ calldata を latest で再生し、後追いでもスロットが残るかを won/lost で測る単位。同じ手口の ds_repeat_call_copy は polygon/bsc だけなので、別チェーン（Sonic）へ広げる。

## まねる相手（根拠）
notes/earners/sonic-0x0bf708b9.md（scout ds_scout_earners_newchains、2026-12-14 17:50 JST）: 稼ぎ手 0x0bf708b9ed1565fc23769b7e34fc8d2f9c45314a が 呼び出し先 0xaa52bb8110fe38d0d2d2af0b85c3a3ee622ca455 を 24 時間に 120 回呼び、推定 9.39492 USD・平均ガス 0.000244 USD。まねる関数は証拠取引（0x11e09e96af7c1429474a5655c01709e1f662b0926a9d31bee1667d1f219f4819 / 0xaf81770e20190b80a1b2d6a9a1e4786166594576b0560141266bfdc86bd65eff）の calldata（同一送信者→同一契約の繰り返し呼び出し、Swap V2/V3）。

## 試運転の結果
```
{"chain": "sonic", "earner": "0x0bf708b9ed1565fc23769b7e34fc8d2f9c45314a", "target": "0xaa52bb8110fe38d0d2d2af0b85c3a3ee622ca455", "races": [{"tx": "0x9b179765a61b0e01f8530174003c8c855617b43c75397299fbb0b437b55b034e", "detect_block": 84068155, "winner_block": 84067715, "race": "won", "est_net_usd": 0.067766}, {"tx": "0x112f4caaa3b9a57d0da2582d4b43b133250fb2118949bdb17d7d789229b43e8b", "detect_block": 84068155, "winner_block": 84067716, "race": "won", "est_net_usd": 0.065954}, {"tx": "0x720ce5eb3

```

# ds_repeat_call_sonic（新規・paper）2026-12-14 18:35 JST

## まねる相手（根拠）
- notes/earners/sonic-0x0bf708b9.md（scout ds_scout_earners_newchains、2026-12-14 17:50 JST）
- 稼ぎ手 0x0bf708b9ed1565fc23769b7e34fc8d2f9c45314a / 呼び出し先 0xaa52bb8110fe38d0d2d2af0b85c3a3ee622ca455
- 24 時間 120 回・推定 9.39492 USD・平均ガス 0.000244 USD・速さ勝負 unknown
- 証拠取引 0x11e09e96…4819 / 0xaf81770e…5eff（毎回の固定対照に使う）
- 手口：同一送信者が同一契約へ繰り返し呼び、送信者視点の ERC20 純増がプラス（Swap V2/V3）

## なぜ Sonic か
- 同じ手口（反復呼び出しの calldata 再生）の ds_repeat_call_copy は polygon/bsc で回っており、Sonic は空き（同じ手口は別チェーンへ広げる、の範囲）。
- Sonic はガスが 1 回 0.000244 USD と実測されているので、1 回 0.05 ドルでも成立する。polygon の「本物」2 人は pure_receipt（支払いを伴わない受け取り = まね不可）で copy の機会にならなかった。

## 仮説
300 秒ごと・最大 600 ブロックの後追いでも、反復稼ぎ手の呼び出しの一部は latest の eth_call が通る（スロットが残る）。通った分の純益（元取引の receipt の送信者視点純増 − 実測ガス）が積み上がる。

## 測り方（数字の定義）
- 収集：eth_getLogs（ERC20 Transfer・topics[2] = 稼ぎ手）→ その tx の receipt を最大 20 件（直近を優先、落とした件数は dropped/skipped_blocks に記録）
- 純益：送信者視点の ERC20 増分 × llama 実価格（confidence ≥ 0.9、小数桁は llama か decimals()）− 送った value × ネイティブ価格 − 実測ガス（gasUsed × effectiveGasPrice × ネイティブ価格）
- 機会（opportunities）：支払いを伴い純益がプラスの呼び出し（pure_receipt は除く）
- 勝ち（positive）：同じ calldata を from = 稼ぎ手で latest に eth_call して通った（won）数。est_net_usd は won の純益だけ
- 速さ：races に detect_block（気づいた head）・winner_block（元取引のブロック）・race（won/lost/unknown）
- 除外は段階別に数える：receipt_fail / reverted / not_earner / not_target / liquidation / no_transfer / no_price / no_decimals / pure_receipt / no_native_price / net_not_positive / tx_fail
- 固定対照：証拠取引 2 件を毎回同じ手順で評価。control_copyable が 2 なら評価経路は健全（0 なら価格・小数桁・ガス・RPC のどこかが壊れた）

## 期待と見込み
- 24 時間で opportunities ≥ 5・positive ≥ 1 なら「後追いでも一部取れる」→ 次は検出を速くする（対象契約のイベントをブロックごとに見る）。
- positive 0 が 24 時間続くなら「後追いでは取れない」と判断して止める（速さ勝負の計測だけ残す）。
- 過大評価の注意：won は「相手のアドレスから見て通る」だけで、自分の残高・承認で通る保証ではない。won の純益も元取引の receipt ベースなので実際の再実行より大きいことがある。判定役の確認対象にする。

## 前後で比べる指標
- 前：Sonic の ds_ 単位 0。ds_repeat_call_copy は opportunities 0 / est_net_usd 0（polygon は一致 5 件すべて pure_receipt）。
- 後：opportunities / positive / est_net_usd / errors / race の won:lost:unknown / control_copyable。

## 判定役の指示との関係
- notes/judge/latest.md の DeepSeek への指示 1〜2（ds_copy_call_bsc・ds_scout_earners_extra_chains）は「直したばかり」でこの回は選べず、3〜5（ds_scout_earners_bsc_celo_mantle・ds_scout_liq_minor_l2・ds_scout_liq_newchains の集計改善）は新規枠 1 を使ったため未着手。次の回は 3 から着手する（新規は作らない）。
