# 改善ループ 2026-12-13 22:00（JST、定時実行）：メモリ不足の解消（runner へ集約）、keeper_paper_convex と arb_paper_celo を追加

## 判定（status 12:45Z 時点）
| bot | 判定 | 根拠 |
|---|---|---|
| liq_paper_aave | 利益の見込みあり（要確認） | Arbitrum と Polygon に open shot（推定純益 +23.87 / +29.22 USD、各 positive 1）。誰にも取られていないのは「不良債権・ダスト」の可能性もある（Morpho の基準データと同じ型）。次回 tail で中身を確認 |
| liq_paper_aave（各市場） | 問題あり（軽微） | plasma（drpc：無料枠で非対応）・fantom（404）・mantle（タイムアウト）がエラー。zksync・celo・linea・metis・soneium・ZeroLend 4市場は users 0（12:45Z は中継の再起動で connection refused が多く、判定は保留） |
| liq_paper_morpho | 機会待ち | 基準 1,843 件（大半が以前からの不良債権）、新規 shot 0。HyperEVM の baseline_positive 133・near_hf 25、Ethereum near_hf 439 |
| liq_monitor_eth | 停止 | 1.1日で清算 0。Aave Ethereum の借り手は liq_paper_aave（29,017 人）、清算者は chain_ledger（毎時）が見ており重複 |
| atomic_arb_arb1 | 取れない（基準データ） | 2,607 回で機会 0（99 プール）。オーナー方針どおり基準として残す（runner の単位へ） |
| keeper_paper_aura / arb_paper_robinhood・ink・soneium | 問題あり → 直した | 一度も起動していない（下記） |

## 直したこと（1件：新しい bot が起動しない）
- 仮説：前回までに作った4本（keeper_paper_aura・arb_paper_robinhood・ink・soneium）と runner が動いていないのは、qd-sync の有効化判定（空き 150MB 未満なら見送り）に毎回引っかかっているから。
- 測定：12:45Z の services.txt で MemAvailable 79MB、稼働 bot 4（atomic-arb・liq-monitor・liq-morpho・liq-paper）。有効化済みの中に新しい4本も qd-runner も無い。
- 原因：t3.micro（909MB）に 1 bot = 1 Python プロセス（各 40〜60MB 程度）を足していく作りの限界。runner（多数の単位を1プロセスで動かす）は前回入ったが、qd-sync は runner を最後に判定するので、空きがあっても先に個別 bot が取ってしまう順番だった。
- 直したこと：
  1. 4本の bot.py の main ループを `new_ctx()` と `tick(ctx)`（1周分）に分け、各フォルダに `unit.py`（runner の単位）を足した。単体でも `python bot.py` で動く。stats.json・paper.jsonl の場所は同じ。4本の deploy/qd-bot-*.service は削除（一度も有効化されていないので停止作業は不要）。
  2. atomic_arb_arb1 も同じく単位にした（基準データは残す。単体の時の 10 秒間隔を 60 秒に）。
  3. qd-sync に `deploy/stopped.txt`（書かれたサービスを停止・無効化）を追加し、有効化より先に実行する。今回 qd-bot-liq-monitor と qd-bot-atomic-arb を記載 → 2プロセス分（推定 80〜100MB）が空く。
  4. qd-sync の有効化は qd-runner を最初に判定する。
  5. services.txt にサービスごとのメモリ（`mem <service> <MB>`）を出す（次回、どれが重いかで止める bot を決める）。
- 期待：次の取り込み（13:00Z〜13:15Z）で liq-monitor と atomic-arb が止まり、空きが 150MB を超えれば qd-runner が有効化される。runner の中で 8 単位（u_gas_monitor・atomic_arb_arb1・keeper_paper_aura・arb_paper_robinhood・ink・soneium・celo・keeper_paper_convex）が動く。
- もし空きが 150MB に届かず runner が skip のままなら：次回 services.txt の mem 行で最も重いサービスを見て、liq_paper_aave の市場を減らすか（users 0 の市場を外す）、オーナーに t3.small（2GB、月 +約 7.5 USD）を提案する。

## 新しい bot（2本、どちらも runner の単位。単体のサービスは持たない）
### keeper_paper_convex（清算以外：keeper 報酬。keeper_paper_aura の手口を Ethereum 本体と別プロトコルへ）
- 仮説：Convex（CRV）と Aura（BAL）の Ethereum の Booster.earmarkRewards(pid) は誰でも呼べ、呼んだ人に earmarkIncentive / FEE_DENOMINATOR の報酬が出る。Ethereum のガスが安い今、大きなプールでは報酬 > ガス代になる時間帯がある。
- 稼いでいる主体の確認：Dune に decoded テーブル convex_ethereum.booster_call_earmarkrewards があり、公開クエリ 8513851「Convex earmarkRewards exact CRV caller incentive and gas」と 8513867（PID 別の収支、90日）が 2026 年に作られている＝呼び出し元が CRV を受け取る keeper 業は現役。ただし結果は期限切れで、オーナーの Dune は実行できないため、呼び出し元の人数・純益の数字は未確認。bot の seen・taken・seen_reward_usd で測る。
- 作り：30 分ごとに全プールの claimable_tokens(staker) を読み、上位3プールだけ eth_estimateGas でガスを見積もる。estimateGas が通らないものは撃たない。
### arb_paper_celo（清算以外：アトミック裁定の移植）
- 仮説：Celo の Uniswap V3 は TVL 305 万ドル・30 日出来高 3,659 万ドル（DefiLlama CLMM/Celo、2026-12-13）。FX 系（cUSD・cEUR・USDT・USDC・CELO）の手数料帯間・3角の価格差が残る。
- 稼いでいる主体：Celo フォーラム（2025-07）で Bancor の ArbFastLane が Celo の Carbon DeFi で月数千件の裁定をしていると報告（利益は非公開）。提案者は「Celo の価格差はほとんど取られていない」と主張。Uniswap V3 側の他者の裁定量は bot の B（Swap ログ）で数える。
- 作り：V2 が無いので、直近 3,000 ブロックの V3 Swap ログを出したアドレスのうち factory() が Uniswap V3 Factory のもの（最大 120）を見る。基準トークンは CELO（ガス代の単位）。Velodrome・Ubeswap・Carbon・Mento は未対応。
- アドレス：developers.uniswap.org の v3-celo-deployments（Factory 0xAfE2…acDEc、QuoterV2 0x8282…a8E8）。

## 次に確かめること
- services.txt：stopped 2件、enabled qd-runner、mem 行、MemAvailable。
- status/runner.scoreboard.json：各単位の runs・last_error。arb_paper_celo の pools > 0、keeper_paper_convex の claimable_ok > 0・disabled が無いこと。
- liq_paper_aave の Arbitrum・Polygon の open shot の中身（不良債権か）。

## 結論
- 取れる：未確定（liq_paper_aave の open shot 2件を確認中）。
- 取れない：atomic_arb_arb1（Arbitrum の主要銘柄の正面裁定）。liq_monitor_eth は重複のため停止。
- infra不足：メモリ（t3.micro 1GB）。runner への集約で当面は回避。集約後も足りなければ t3.small を提案する。

出典：https://developers.uniswap.org/docs/protocols/v3/deployments/v3-celo-deployments 、https://docs.convexfinance.com/convexfinance/faq/contract-addresses 、
https://defillama.com/protocols/clmm/celo 、https://forum.celo.org/t/creating-the-next-fx-market-a-strategy-to-attract-liquidity-to-celo/11840 、
https://dune.com/queries/8513851 、https://dune.com/queries/8513867
