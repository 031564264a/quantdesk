# 改善ループ 2026-12-13 22:15（JST、定時実行）：中継の OOM を修正、Plasma の RPC、keeper_probe_equilibria を追加

## 判定（status 12:50Z。前回 22:00 の push はまだ取り込み前）
- 稼働 bot 4（atomic-arb・liq-monitor・liq-morpho・liq-paper）。runner は未起動（前回の修正は 13:00Z 以降に反映の見込み）。
- 判定は前回ノート（2026-12-13-2200-loop-runner-convex-celo.md）と同じ。

## 直したこと 1：中継（qd-relay）がメモリ不足で強制終了を繰り返していた
- 仮説：各 bot の「Connection refused」と空きメモリ不足は、中継が落ちて再起動しているせい。
- 測定：services.txt（12:50Z）に `qd-relay.service: A process of this unit has been killed by the OOM killer`（12:48Z）、`396.3M memory peak`、再起動 6 回（12:37Z にも SIGKILL）。空きは再起動直後で 277MB。
- 原因：rpc_relay.py のキャッシュが期限切れの項目を一切捨てていなかった。2 秒だけ共有するはずの結果（eth_getLogs の大きな応答を含む）が全部残り続け、liq_paper_aave の 28 市場のログ取り込みで数百 MB に膨らんだ。サーバーのメモリの大半はこれで、bot を増やせない原因でもあった。
- 直したこと：eth_getLogs・eth_estimateGas はキャッシュしない。64KB を超える結果は共有しない。件数の上限 2,000（古い順に捨てる）、200 件入れるごとに期限切れを掃除。GET / の stats に cache_entries を出す。テストを1本追加（上限・ログを入れない・大きな結果を入れない）。
- 期待：中継は数十 MB で安定し、OOM と bot の connection refused が止まる。空きが増えて runner の有効化も通るはず。次回 services.txt の relay の NRestarts が増えないこと・mem 行で確かめる。

## 追記：13:00Z の status
- 中継が 12:48Z に再起動して空きが一時的に増え、古い同期スクリプトが単体サービス4本（arb-ink・arb-robinhood・arb-soneium・keeper-aura）と qd-runner を有効化した（稼働 8、空き 136MB）。
- 4本は runner の単位にも移したので二重に動く（同じ stats.json に2つが書く）。deploy/stopped.txt に4本を足し、次の同期で単体の方を止める。

## 直したこと 2：Plasma の RPC
- liq_paper_aave の plasma が全件エラー（dRPC：「chain is not available on free plan」）。dRPC の行を外し、公開 RPC（rpc.plasma.to）だけにした（中継の再起動で反映）。

## 新しい単位：keeper_probe_equilibria（清算以外：keeper 報酬の第1段階）
- 仮説：Equilibria（Pendle 版の Convex）の pendleBooster.earmarkRewards も、Convex / Aura と同じく呼んだ人に報酬が出る作りなら、TVL の小さい（DefiLlama 約 645 万ドル）＝放置気味の場所で keeper 報酬が取れる。
- 稼いでいる主体：Dune に equilibria_ethereum.pendleboostermainchain_call_earmarkrewards と equilibria_multichain.pendleboostersidechain_call_earmarkrewards（Arbitrum・Optimism）の decoded テーブルがある＝外部からの呼び出しが実在。報酬の割合と呼び出し元はソースを読めておらず未確認。
- 作り：撃たずに測るだけ。Booster のコード・poolLength・earmarkIncentive / FEE_DENOMINATOR、earmarkRewards の estimateGas、Booster のログを出した取引の呼び出し元とガス代を 30 分ごとに数える（Ethereum・Arbitrum・Sonic・Plasma）。報酬ありと分かれば次回 shot を出す形にする。
- アドレス：docs.equilibria.fi の deployed-contracts（Ethereum・Arbitrum 0x4D32…26bF、Sonic 0x9208…A3B8、Plasma 0xd6eC…d54f）。

## 測定（文献）：Base・OP の正面裁定は速さ勝負＝infra不足
- Flashbots の調査（2026-06、Base、2025-06〜2026-02）：成功した裁定 2,137 万件に対し bot アドレス 4,365、スパム取引 9.86 億件。「成功1件の裏に失敗が約350回」。
- 結論：Base・Optimism のような大きな OP Stack の主要プールでの循環裁定は作らない（infra不足）。小さいチェーン（Celo・Ink・Soneium・Robinhood）の B（他者の裁定の数）で、同じ状況かを確かめる。

## 次に確かめること
- relay の NRestarts と mem、MemAvailable、qd-runner が enabled か。
- runner.scoreboard.json：各単位の runs・last_error。keeper_probe_equilibria の probe.incentive と top_callers。

## 結論
- 取れる：未確定。
- 取れない：Base・OP の主要プールの循環裁定（infra不足）。
- infra不足：上記。メモリ不足の主因は中継のキャッシュだった（サーバー増強は当面不要の見込み）。

出典：https://docs.equilibria.fi/integration/deployed-contracts/ethereum 、https://docs.equilibria.fi/integration/deployed-contracts/arbitrum 、
https://collective.flashbots.net/t/to-wait-or-to-probe-arbitrage-competition-on-high-throughput-blockchains/5759 、https://defillama.com/protocol/equilibria
