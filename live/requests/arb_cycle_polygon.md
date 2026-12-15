# 本番化の申請書：arb_cycle_polygon（2026-12-15 23:20、Opus）

**状態：準備済み（オーナーのデプロイ・入金・承認待ち）。** オーナー指示（12-15 22:40「paper で利益が出る可能性のあるやつは全部デプロイする」）に合わせ、
live-release 1A（失敗しても損がガス代だけ／paper の推定で 1 回プラス → 候補、送る直前に毎回試算）で出す。
試し打ち（qd-bot-arb-cycle-dryrun、鍵なし・送らない）は qd-sync が自動で有効化する。成績は wiki status/live_arb_cycle_polygon.stats_dryrun.json。

## 何をするか
Polygon の Uniswap v3 と V2 型 DEX（QuickSwap v2・SushiSwap v2）のあいだで、USDC → WPOL／WETH → USDC の往復に歪みがあれば、
Aave v3 のフラッシュローンで借りて 1 取引で回す（元手不要）。新しいブロックごとに全部のルート × 4 つの額（5・25・100・400 USDC）を試算。
- 根拠（数字）：bots/ds_arb_paper_polygon（paper）で推定純益プラス 20 回・合計 153.8 ドル。最大は 1 回 +15.0 ドル
  （100 USDC を Uniswap v3 0.05% で WPOL 1,604.8 に替え、V2 型で売り戻す。どちらの脚も実見積もり、ガス 0.004 ドル）。
  ただし、いつも出るものではない（直近の最良は −0.58%）。一過性の歪みを拾う手口。
- まねた相手：notes/earners/polygon-0xb747a8d8.md（V2 型 DEX の往復）と、paper の bots/ds_arb_paper_polygon。

## 1 回の最大損失とその保証（guarantor: flashloan_revert）
- 返済できない・利益が minProfit 未満なら全体がリバート（失うのはガス代だけ）。送る直前に本物の契約で同じ取引を eth_call し直し、プラスのときだけ送る。
- 送る前：eth_estimateGas×1.3 × maxFee × POL 価格が 0.5 ドル以下、maxFee が max_gas_gwei.polygon（500 gwei）以下、停止スイッチなし、1 日の損失 2 ドル未満。
- 呼べるのは owner（KMS のアドレス）だけ。Aave のコールバックは自分が始めた借入の中だけ、プールのコールバックは呼んでいるプールからだけ。
- テスト：Foundry 4 件（利益・歪みなしでリバート・最低利益・権限）、pytest 2 件（ローカル EVM で全ルートを 1 回にまとめた試算 → プラスの片方向だけ選ぶ）。

## 必要な残高
Polygon の POL（ガス代）。1 回 0.005〜0.05 ドル程度なので 1〜2 ドル分で足りる。運用資金は不要（フラッシュローン）。デプロイは数セント。

## オーナーがやること（サーバーで、sudo -iu ubuntu のあと）
1. KMS のアドレス 0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3 に Polygon の POL を 1〜2 ドル分入れる。
2. デプロイと起動：
```
cd ~/quantdesk && git pull && cd live/bots/arb_cycle_polygon
KMS_KEY_ID=e84fd293-5ce9-48dc-9238-24420575dbe4 ~/qd/bin/python deploy_contract.py            # 見積もりだけ
KMS_KEY_ID=e84fd293-5ce9-48dc-9238-24420575dbe4 ~/qd/bin/python deploy_contract.py --send | tee /tmp/deploy_arb.txt
A=$(grep -o '契約のアドレス: 0x[0-9a-fA-F]*' /tmp/deploy_arb.txt | grep -o '0x[0-9a-fA-F]*'); echo "A=$A"
printf 'KMS_KEY_ID=e84fd293-5ce9-48dc-9238-24420575dbe4\nCONTRACT_POLYGON=%s\n' "$A" | sudo tee /etc/quantdesk/arb_cycle_polygon.env
echo '{"X_total_at_risk_usd": 10, "x_per_tx_usd": 0.5, "n_daily_loss_usd": 2}' | sudo tee /etc/quantdesk/live-approved/arb_cycle_polygon.json
sudo cp qd-live-arb-cycle-polygon.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now qd-live-arb-cycle-polygon
sleep 8; systemctl status qd-live-arb-cycle-polygon --no-pager | head -5
```
止める：`sudo touch /etc/quantdesk/KILL`（全本番 bot）または `sudo systemctl stop qd-live-arb-cycle-polygon`。
