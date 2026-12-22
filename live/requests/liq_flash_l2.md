# 本番化の申請書：liq_flash_l2（2026-12-14 19:55、Opus）

**状態：2026-12-14 20:31 JST、オーナーが本番で起動（Base のみ）。** 契約 0x9009cbd02d11437dc0c61e2bf905859781f2d981（Base）。資金は Ethereum から Base へブリッジした 0.0074 ETH（約 $10.77）。
条件 1A はオーナーの判断（「プラスになった時点で採用」）により、送信直前の同じ取引の試算で毎回確かめる形にした。以下は起動前の記述。

**（起動前）状態：準備済み・条件 1A の証拠待ち。** コードとテストはそろっている。本番の条件 1A（同じトランザクションの試算で 1 回でもプラス）は、
試し打ち（`qd-bot-liq-flash-dryrun`）が最初のプラスを出した時点で満たす。それまでオーナーは 6〜9 を行わないでください。
プラスが出たら、この申請書の「証拠」に記録して知らせます。

## 何をするか
Aave v3 の小口（借入 20〜5,000 ドル）の清算を、Polygon・Arbitrum・Base で行う。
1 つのトランザクションで完結：フラッシュローンで借りる → `liquidationCall` → 担保を Uniswap v3 で替える → 返す → 残り（利益）を owner へ。

- まねた相手：`notes/earners/ethereum-0xaa8931c0.md`（Aave の `liquidationCall` を呼ぶ、u_earner_verify で本物と確認済みの清算者）
- 見つけ方：`bots/fast_aave_small`（paper、0.5 秒ごとの見張り）と同じ考え方で書き直した
- 正当性：清算は Aave が外部の清算者に依頼している仕組み。割り込み・脆弱性の悪用・オラクル操作はしない。

## ファイル
| 種類 | 場所 |
|---|---|
| 契約 | `live/bots/liq_flash_l2/contracts/src/FlashLiquidator.sol`（コンパイル済み：`FlashLiquidator.json`、solc 0.8.24） |
| bot | `live/bots/liq_flash_l2/bot.py`（MODE=dryrun／send） |
| 本番のサービス | `live/bots/liq_flash_l2/qd-live-liq-flash-l2.service`（deploy/ に置かないので自動では有効にならない） |
| 試し打ちのサービス | `deploy/qd-bot-liq-flash-dryrun.service`（鍵・送信なし、paper レーン） |
| デプロイ（オーナー用） | `live/bots/liq_flash_l2/deploy_contract.py` |
| テスト | `contracts/test/FlashLiquidator.t.sol`（Foundry 8 件）、`tests/test_liq_flash_l2.py`（8 件、うち 4 件はローカル EVM） |

## 期待値（正直な見込み）
- 直近 24 時間の清算は、見張っている市場全体で 1〜2 件（notes/problems.md）。小口に限るとさらに少ない。
- 1 件の利益は、借入 100 ドルならボーナス 5% − 手数料 0.05% − スワップ手数料 ≒ 4 ドル前後、ガス代は Polygon・Base で 0.01〜0.05 ドル。
- **先を越されることが多い前提**（無料 RPC）。先を越されると取引はリバートし、ガス代（数セント）だけ失う。
- 期待値は「月に数件取れれば数ドル〜十数ドル」。まずは条件 1A の証拠で、本当に取れる機会があるかを確かめる。

## 1 回の最大損失とその保証（guarantor: flashloan_revert）
- 利益が `minProfit` に届かなければ契約全体がリバート → トークンは動かず、失うのはガス代だけ（テスト：`test_reverts_when_profit_below_min`、`test_not_enough_profit_reverts_gas_only`）。
- スワップの最低受取額 = ローン＋手数料。返せない取引は必ずリバート（`test_reverts_when_swap_cannot_repay`）。
- `minProfit` = max(試算の 8 割, ガス代の上限＋0.02 ドル)。滑りやガスの急変でも赤字の取引は通らない。
- 送る前に `gasLimit × maxFeePerGas × 現地通貨の価格（＋Base の L1 手数料の目安 0.02 ドル）≤ 0.5 ドル`（x_per_tx_usd）を確かめる。
- `maxFeePerGas` と base fee は `max_gas_gwei`（polygon 500・arbitrum 0.5・base 0.5）を超えない。Ethereum は 0 なので動かない。
- 呼べるのは owner（KMS のアドレス）だけ。フラッシュローンのコールバックは自分が始めたときだけ受け付ける（`test_only_owner`、`test_callback_rejects_outsiders`）。

## 1 日の損失上限
リバートや受領書の無い送信のガス代を日ごと（UTC）に `ledger.json` へ足し、`n_daily_loss_usd`（20 ドル、全部の本番 bot の合計。12-23 オーナー指示）に届く送信はしない。

## 必要な残高（合計 10 ドル以内：X_total_at_risk_usd）
| チェーン | 通貨 | 額の目安 | 用途 |
|---|---|---|---|
| Polygon | POL | 2 ドル分 | デプロイ（約 0.01 ドル）とガス |
| Base | ETH | 3 ドル分 | デプロイ（約 0.05 ドル）とガス |
| Arbitrum | ETH | 3 ドル分 | デプロイ（約 0.05 ドル）とガス |
2026-12-14 20:07：オーナーが Ethereum 本体の KMS アドレスに約 1,800 円分の ETH を入金。Ethereum は使わないので、`bridge_eth_to_base.py`（オーナーが実行）で Base へ移す。
運用資金は要らない（フラッシュローンなので元手ゼロ）。利益は借りた資産（USDC など）で owner のアドレスに届く。まずは Polygon だけでも始められる。

## 止める条件
- `/etc/quantdesk/KILL` を作る（全本番 bot が次の送信の前に止まる）／`sudo systemctl stop qd-live-liq-flash-l2`
- 自動：1 日の損失が 20 ドル（全部の本番 bot の合計）、ガス価格が上限超え → その日はその分を送らない
- Opus の判断で止めるとき：1 週間でリバートの合計がプラスの合計を上回ったら、停止を提案する

## 証拠
- テスト（2026-12-14 19:55、作業環境）：Foundry 8/8、pytest 8/8（全体 82 passed）。
  ローカル EVM で「デプロイ前の試し打ち（state override）が利益 4.95 を返す」「自作の署名で送った清算が通り利益が owner に届く」
  「利益不足でリバートしガス代だけ減る」「署名した作成トランザクションで owner が正しく入る」を確かめた。
- 実チェーンのフォーク試験：作業環境からチェーンの RPC に届かないため未実施。代わりに、試し打ちが**実チェーンの最新状態**で
  同じトランザクションを eth_call するので、同じ確認になる（`wiki status/live_liq_flash_l2.stats_dryrun.json`・`.dryrun.tail.jsonl`）。
- 条件 1A：**まだ無い**（試し打ちの sim_positive が 1 以上になったらここに tx の元のブロック・借り手・試算の純益を書く）。

## オーナーがやること（1A の証拠が出てから）
1. `live/limits.yaml` の上限を確認する（今の値：合計 150・1 回 2・1 日 20 ドル、12-23、max_gas_gwei は上のとおり）。
2. KMS のアドレス `0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3` に、上の表の額だけ入金する（中間ウォレット）。
3. 送信に使うライブラリを入れる（初回だけ）：`/home/ubuntu/qd/bin/pip install rlp eth-keys boto3`
   続けて、サーバーで契約をデプロイする（チェーンごと）：
   ```
   cd /home/ubuntu/quantdesk/live/bots/liq_flash_l2
   KMS_KEY_ID=e84fd293-5ce9-48dc-9238-24420575dbe4 /home/ubuntu/qd/bin/python deploy_contract.py polygon          # 見積もり
   KMS_KEY_ID=e84fd293-5ce9-48dc-9238-24420575dbe4 /home/ubuntu/qd/bin/python deploy_contract.py polygon --send   # 送信
   ```
4. 環境ファイルを作る（root 所有、秘密は入れない）：
   ```
   sudo tee /etc/quantdesk/liq_flash_l2.env <<'X'
   KMS_KEY_ID=e84fd293-5ce9-48dc-9238-24420575dbe4
   CONTRACT_POLYGON=0x（3 で表示されたアドレス）
   X
   ```
5. 承認ファイルを作る（上限は limits.yaml 以下）：
   ```
   echo '{"X_total_at_risk_usd": 10, "x_per_tx_usd": 0.5, "n_daily_loss_usd": 2}' | sudo tee /etc/quantdesk/live-approved/liq_flash_l2.json
   sudo chmod 644 /etc/quantdesk/live-approved/liq_flash_l2.json
   ```
6. 起動する：
   ```
   sudo cp /home/ubuntu/quantdesk/live/bots/liq_flash_l2/qd-live-liq-flash-l2.service /etc/systemd/system/
   sudo systemctl daemon-reload && sudo systemctl enable --now qd-live-liq-flash-l2
   ```
   止める：`sudo touch /etc/quantdesk/KILL` または `sudo systemctl stop qd-live-liq-flash-l2`

## 追記 12-14 22:30 JST（Opus）：借り手の一括取り込み（P24）
- 本番が 22:15 まで候補 0 なのは、借り手を直近 30 日の Borrow ログ（Base 320 人）だけで集めているため。Aave Base の借入のある利用者は約 6 万人（liq_paper_aave がサブグラフで取得済み）。
- bot.py に The Graph（Aave 公式サブグラフ）からの一括取り込みを足した。環境変数 GRAPH_API_KEY が無ければ今までどおり（本番の動きは変わらない）。1 回の損失の上限・送る条件は変えていない。
- まず dryrun（run_dryrun.sh、鍵なし・送らない）で borrowers・watching・candidates が増えるのを次の回に確かめる。
- オーナーの判断（本番に反映する場合のみ）：本番の起動時に GRAPH_API_KEY を渡す（例：/etc/quantdesk/liq_flash_l2.env ではなく、run_dryrun.sh と同じく Secrets Manager から読む起動スクリプトに ExecStart を替える）→ 再起動。AI は行わない。
