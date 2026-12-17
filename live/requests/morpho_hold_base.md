# 本番申請：morpho_hold_base（Base の Morpho Blue、自己資金で清算して担保を持つ）

2026-12-17 Opus。オーナー指示 14:51「ある程度なら減ってもいいから増やせるようにして」・14:55 の回答「損失は合計 10 ドルまで」「自己資金型の本番 bot を作る」。

## 何をするか
- Morpho Blue（0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb）の清算できる借り手のうち、借入が WETH の市場だけを 10 秒ごとに調べる。
- KMS のアドレスの WETH で 1 回 3 ドルまで返済し、担保（ボーナス込み）をそのまま受け取って持つ。売らない。
- まねた相手：EOA 0xb0a7dec8…（証拠 0x6ea275f0…5464、+68.47 ドル）・0xbfd2b1f2…（証拠 0x42ced998…f55c、300 秒より後）。notes/earners/2026-12-17-base-morpho-ownfunds.md。
- 試し打ち（qd-bot-morpho-hold-dryrun、実資金なし）は自動で動き、stats_dryrun.json に同じ判断を書く。

## 損失の上限（guarantor: fixed_size_cap）
| 項目 | 値 |
|---|---|
| 1 回の返済 | 3 ドルまで |
| 1 回の最大損失の見込み | 返済 × 値下がり 15% ＋ ガス代 ≤ 0.5 ドル（limits.yaml の x_per_tx_usd） |
| 合計 | 持っている担保の元値 ＋ これまでの損失 ≤ 10 ドル（X_total_at_risk_usd） |
| 1 日 | ガス代の合計 ≤ 2 ドル（n_daily_loss_usd） |
| ガス | gasLimit ≤ 60 万、maxFeePerGas ≤ 0.5 gwei（max_gas_gwei.base） |
| 停止 | /etc/quantdesk/KILL |

## 正直なリスク
- 利益は担保を Morpho のオラクル価格で数えた**評価益**。担保は売れないから残っていることがあり、売ると評価より安い・売れないことがある。
- 担保の値下がりで損をする。最悪、担保の価値が 0 になれば 1 回 3 ドル（合計で最大 10 ドル）を失う。
- 担保は KMS のアドレスに残る。売るかどうかはオーナーが決める（ダッシュボード・stats の held に一覧）。
- 返済用に ETH を 3.5 ドル分ずつ WETH に包む。ガス代のために 0.0015 ETH（約 2 ドル）は ETH のまま残す。

## オーナーがやること（サーバーで 3 行）
```
echo '{"X_total_at_risk_usd": 10, "x_per_tx_usd": 0.5, "n_daily_loss_usd": 2}' | sudo tee /etc/quantdesk/live-approved/morpho_hold_base.json >/dev/null && sudo chmod 644 /etc/quantdesk/live-approved/morpho_hold_base.json
sudo cp /home/ubuntu/quantdesk/live/bots/morpho_hold_base/qd-live-morpho-hold-base.service /etc/systemd/system/ && sudo systemctl daemon-reload
sudo systemctl enable --now qd-live-morpho-hold-base
```
止めるとき：`sudo systemctl stop qd-live-morpho-hold-base`（全部止めるなら `sudo touch /etc/quantdesk/KILL`）。
