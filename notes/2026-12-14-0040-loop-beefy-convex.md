# 改善ループ 2026-12-14 00:40（JST）：新規 keeper_paper_beefy（13 チェーンの Beefy harvest 報酬）、keeper_paper_convex の読み取りを軽く

前提：同じ時間に別の改善ループ（95a74cf、00:29）が走り、arb_paper_ink・celo・soneium の getLogs の修正と Celo の主体の調査を先に push した。
こちらも同じ修正を作っていたが、push 前に気づいて捨て、向こうを採用した（重複を避けるため、作業の前と push の前に origin/main を確かめる）。
wiki の status は 13:45Z が最新（この回の開始 15:22Z の 1 時間半以上前）。DeepSeek の判定は 13:30Z のもの。

## 判定（DeepSeek：fix 6・wait 5）との違い
- keeper_paper_aura（fix）：既に止めてある（ENABLED=False、Aura は AIP-78 で引き出しのみ）。判定役が止めた単位の古い status を読んでいる。判定の対象から外すのは次の課題。
- arb_paper_soneium（fix）：別ループと同じ見立て。不具合ではなく「機会がガス代に届かない」。
- 他（ink・celo・liq 系）は別ループの判定に同意。

## A. 直したこと：keeper_paper_convex（DeepSeek：fix、out of gas）
- 測定：status で convex は pools 461・cycles 0・errors 5。DeepSeek の要約では out of gas が 4 件。直近の 1 件は中継の再起動による切断。
- 原因：claimable_tokens は非 view（ゲージの checkpoint を走らせる）で 1 件 10〜30 万ガス。50 件を 1 回の multicall にまとめると、
  公開 RPC の eth_call のガス上限（多くは数千万）を超える。
- 修正：claimable_tokens は 10 件ずつ読む（CLAIM_BATCH）。Aura（Ethereum）の対象を外した（AIP-78 で earmark の対象が無い）。古い aura の成績は消す。
- 前後の比較：次の status で convex の cycles（修正前 0）・claimable_ok（修正前 なし）・errors を見る。
- 注意：Ethereum 本体は live/limits.yaml の対象外。この単位は「稼いでいる主体の量」を測る基準データ。

## B. 新しい単位：keeper_paper_beefy（清算以外：keeper 報酬）
- 稼いでいる主体（notes/earners/sonic-0x03d9964f.md）：Sonic の Beefy strategy の Harvest が全部 1 アドレスから約 1 日 1 回。Polygon の strategy は Harvest の間が最大 6 か月空く。
  Dune の公開クエリ（Beefy harvest 関係 5 件）は保存結果が切れていて読めず、この Dune は読み取りのみで実行できない。
- 仮説：harvest(address) は誰でも呼べ、callReward()（ネイティブ建て）で報酬が事前に分かる。L2 のガス代は数セントなので、
  公式 harvester の 1 日 1 回より前に callReward がガス代を超える strategy があれば取れる。失うのはガス代だけ（gas_only、0.5 ドル以下だけ数える）。
- 作り：runner の単位 1 つで 13 チェーン（arbitrum・base・optimism・polygon・sonic・linea・avalanche・mantle・scroll・zksync・gnosis・bsc・metis）、
  Beefy API /vaults の active な strategy（1 チェーン最大 400）を 15 分ごとに multicall で読む。上位 2 件だけ estimateGas。
  lastHarvest が進んだら harvest を数え、StratHarvest ログから呼んだ人（harvesters）を数える。
- 別プロセスは増やしていない。/vaults は大きいので 12 時間に 1 回だけ取り、必要な列（chain・strategy）だけ strategies.json に残す。
- 不確かな点：callReward() の無い新しい型の strategy がどれだけあるか（callreward_ok で分かる）。/vaults の大きさとメモリ（qd-runner のメモリを次回見る）。
  このセッション（クラウド）からは中継に届かないので、オンチェーンでは確かめていない。

## 見送り
- Aave 互換フォークの市場追加（objective）：オンチェーンの確認が必須だが、このセッションからは RPC に届かない（公開 RPC への直接の接続も許可されない）。サーバー側の tools/verify_chains に任せる。

## 結論
- 取れる：未確定（keeper_paper_beefy の best_net_usd・still_open・harvesters を見る）。
- 取れない：なし（新規）。
- infra不足：このセッションからのオンチェーン確認。wiki の status の取り込みが 1 時間半以上止まっている可能性（qd-sync が activating のまま）。

出典：https://docs.beefy.finance/developer-documentation/strategy-contract 、https://docs.beefy.finance/developer-documentation/beefy-api 、
https://docs.beefy.finance/ecosystem/beefy-bulletins/beefy-finance-fees-breakdown 、https://sonicscan.org/address/0x669e3FAB6Ce236894ae6ffF9b6C6C6Dc1bB1aEf4 、
https://polygonscan.com/address/0xB19ef8aE7528D74B747fbE16b46a394A02ccB14b
