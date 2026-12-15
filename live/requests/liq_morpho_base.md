# 本番化の申請書：liq_morpho_base（2026-12-15 19:55、Opus）

## 2026-12-15 23:20 追記：契約 v2（Aerodrome 対応）の再デプロイのお願い
オーナー指示（22:40「Aerodrome でも売れる清算プログラムを作る」）で契約を v2 にした。
- なぜ：本番の試算は 2,070 人ぶん全部リバート（sim_ok 0）。Base の Morpho で清算されている担保（TOSHI・WMTX・KTA・USR など）の流動性は Aerodrome にあり、
  v1 は Uniswap v3 の直のプールしか使えなかった（notes/2026-12-15-2105-morpho-missed.md）。リバートの 4 割は Panic（不良債権で全量の清算が桁あふれ）。
- v2：ルーターを使わずプールを直接呼ぶ。Uniswap v3・Aerodrome Slipstream（3 つの工場）・Aero の新しい CL・Aerodrome 旧プール・Aero の新プール（MEV 税込み）・Uniswap v2 を、
  直接または WETH・USDC 経由の 2 段で通す（最大 3 段）。清算量も全量・半分・9 割を試す。工場のアドレスは公式の配置一覧で確かめた（bot.py の冒頭）。
- 保証は同じ（atomic_revert：返済額に届かなければ SwapShort、利益不足は NotEnoughProfit でリバート）。プールのコールバックは「いま呼んでいるプール」からだけ受け付ける。
- テスト：Foundry 9 件（集中流動性・Aerodrome 旧プール・Aero 新プール・2 段・利益不足・返済不足・ルート不正・権限と偽プール・USDT 型）、pytest 6 件。
- 今の本番（v1 の契約）のままでも bot は止まらない：起動時に契約が v2 でないと分かると（contract_outdated=true）送らず、v2 を仮に置いた試算だけ記録する（outdated_sim）。
  試し打ち（qd-bot-liq-morpho-dryrun）は qd-sync が新しいコードで自動で再起動する。
- オーナーがやること（サーバーで、sudo -iu ubuntu のあと）：
```
cd ~/quantdesk && git pull && cd live/bots/liq_morpho_base
KMS_KEY_ID=e84fd293-5ce9-48dc-9238-24420575dbe4 ~/qd/bin/python deploy_contract.py --send | tee /tmp/deploy_morpho2.txt
A=$(grep -o '契約のアドレス: 0x[0-9a-fA-F]*' /tmp/deploy_morpho2.txt | grep -o '0x[0-9a-fA-F]*'); echo "A=$A"
printf 'KMS_KEY_ID=e84fd293-5ce9-48dc-9238-24420575dbe4\nCONTRACT_BASE=%s\n' "$A" | sudo tee /etc/quantdesk/liq_morpho_base.env
sudo systemctl restart qd-live-liq-morpho-base     # 21:20 の見張り拡大（3bbc7975）もこれで入る
```
  古い契約に残高は無い（利益は毎回 owner に送っている）ので、そのまま放置してよい。


**状態：2026-12-15 19:46 JST、オーナーが本番で起動（Base）。** 契約 0x44b5842349d17a4352f85c123bee822a8e2319c4（デプロイ tx 0x48eea5cd…25b8、status 0x1）。gate 通過、active。

**（起動前）状態：準備済み。** オーナー指示（19:34「大手の活発な市場でも拾える利益は必ず拾い切る。手法ではなく利益を最優先」）に合わせ、
live-release 1A（paper の推定で 1 回プラス → 候補、送る直前に毎回試算）で出す。試し打ち（qd-bot-liq-morpho-dryrun）は qd-sync が自動で動かす。

## 何をするか
Morpho Blue（Base）の清算。HF<1 になった借り手を、新しいブロックごとに見つけ、清算の取引そのものを試算して、プラスなら送る。
- 根拠（数字）：u_liq_missed の 24 時間（12-15 19:15）で、遅い bot でも取れた清算は 14 市場で 1.99 ドル、うち 1.89 ドル（7 件）が Morpho Base。
  Morpho Base の清算は 24 時間に 106 件、清算者の純益の合計 3.4 万ドル（ほとんどは同じブロックで速い bot が取る）。
- まねた相手：Morpho の liquidate を呼んでいる清算者（u_liq_missed の morpho_base.top_liquidators）。見張りは bots/fast_morpho_base の写し。
- 元手は要らない：Morpho が担保を先に渡し、コールバックの後で返済を引き取る（手数料なし）。

## 1 回の最大損失とその保証（guarantor: atomic_revert）
- 利益が minProfit 未満なら全体がリバート（失うのはガス代だけ）。返済に足りないスワップもリバート。
- 送る前：実際の取引の eth_estimateGas×1.3 × maxFee × ETH 価格（＋L1 手数料 0.02 ドル）が 0.5 ドル以下、maxFee が max_gas_gwei.base 以下、停止スイッチなし、1 日の損失 2 ドル未満。
- 呼べるのは owner（KMS のアドレス）だけ。テスト：Foundry 6 件、pytest 4 件（ローカル EVM で試算・利益の選択・利益不足のリバート）。

## 必要な残高
Base の ETH（既にある約 10.7 ドル分を Aave の bot と共用）。デプロイは数セント。

## オーナーがやること（サーバーで、sudo -iu ubuntu のあと）
```
cd ~/quantdesk && git pull && cd live/bots/liq_morpho_base
KMS_KEY_ID=e84fd293-5ce9-48dc-9238-24420575dbe4 ~/qd/bin/python deploy_contract.py --send | tee /tmp/deploy_morpho.txt
A=$(grep -o '契約のアドレス: 0x[0-9a-fA-F]*' /tmp/deploy_morpho.txt | grep -o '0x[0-9a-fA-F]*'); echo "A=$A"
printf 'KMS_KEY_ID=e84fd293-5ce9-48dc-9238-24420575dbe4\nCONTRACT_BASE=%s\n' "$A" | sudo tee /etc/quantdesk/liq_morpho_base.env
echo '{"X_total_at_risk_usd": 10, "x_per_tx_usd": 0.5, "n_daily_loss_usd": 2}' | sudo tee /etc/quantdesk/live-approved/liq_morpho_base.json
sudo cp qd-live-liq-morpho-base.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now qd-live-liq-morpho-base
sudo systemctl restart qd-live-liq-flash-l2     # Aave の bot に「小口も拾う」変更を入れる
sleep 8; systemctl status qd-live-liq-morpho-base --no-pager | head -5
```
止める：`sudo touch /etc/quantdesk/KILL`（全本番 bot）または `sudo systemctl stop qd-live-liq-morpho-base`。
