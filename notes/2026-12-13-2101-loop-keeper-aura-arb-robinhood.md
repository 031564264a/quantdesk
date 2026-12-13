# 改善ループ 2026-12-13 21:01（JST）：判定・修正2件・新 bot 2本（keeper_paper_aura、arb_paper_robinhood）

## 判定（wiki の status 2026-12-13T11:45Z 時点）
| bot | 判定 | 根拠 |
|---|---|---|
| liq_paper_aave | 利益の見込みあり（要確認）／一部問題あり | Polygon で est_net +29.24 USD の shot が10分以上 open（誰も清算していない）。Arbitrum の shot（+23.9）も open 待ち。多くの市場で last_error が「127.0.0.1:8545 に接続できない」＝中継の再起動時の一時エラー。celo（eth_blockNumber が無い RPC）・plasma（dRPC 無料枠で不可）・fantom（404）は RPC 側の問題。zksync・linea・metis・soneium・etherfi・spark_gnosis は users 0（過去の走査がまだか、取れていない）。 |
| liq_paper_morpho | 問題あり → 直した | Ethereum shots 1364 など、起動時の一覧（以前から放置された HF<1、担保0の不良債権が多い）を全部 shot として数えていた。open/lost/recovered はまだ0。 |
| atomic_arb_arb1 | 機会待ち（基準データ） | 2333 回でガス控除後プラス0。主要銘柄の正面裁定は取れない、という基準どおり。 |
| liq_monitor_eth | 機会待ち | HF<1.05 が11件、清算0件（平常時）。 |

## 直したこと（2件）
1. **qd-sync の新サービス自動有効化が動かない**：deploy/ が変わると先に `cp deploy/*.service /etc/systemd/system/` するため、
   続く「/etc に無ければ有効化」の判定が常に「ある」になり、新しい bot が一度も有効化されない。
   → `systemctl is-enabled` で判定するように直した（メモリ不足で見送った時も、次の周回で再挑戦する）。
2. **liq_paper_morpho：基準（起動時に既にあった HF<1）と新規を分けた**（objective の作業順 1）。
   - 1回目の一覧は baseline として数えるだけ（baseline / baseline_bad_debt / baseline_positive）。shot にしない。
   - 2回目以降に新しく HF<1 になったものだけ shot。担保 < 借入のものは shots_bad_debt として別に数える。
   - 集計の形式が変わるので、stats は schema v2 として一度リセットした（paper.jsonl は残す。reset 行を記録）。

## 新しい bot（2本）
### keeper_paper_aura（清算以外：keeper 報酬）
- 仮説：Aura の L2 版 BoosterLite（0x98Ef32edd24e2c92525E59afc4475C1242a30184、arbitrum/base/optimism/polygon/gnosis/avalanche で同じアドレス。
  出典 aurafinance/aura-contracts tasks/deploy/*-config.ts）の `earmarkRewards(pid, zro)` は誰でも呼べて、呼び手に earmarkIncentive（BAL の一定割合）が払われる。
  L2 では呼ぶ人が少なく、報酬が貯まったまま放置されているプールがあるかもしれない。
- 稼いでいる主体の確認：Basescan の BoosterLite に Earmark Rewards の呼び出しが 2026-04〜05 に10件、呼び出し元は3者
  （0xD49C…6A49 が1分間に7件＝bot、0x5452…8bA4、0x123c…e5A3）。2件は LZ 手数料 0.0013〜0.0015 ETH（約2ドル）付き。
  5月以降の呼び出しは見えない（放置の可能性）。Fraxtal は 2025-11 以降動きなし。Convex の L2 版は呼び手報酬が無い（Booster.sol に incentive なし）ので対象外。
- 測り方：15分ごとに全プールの claimable_tokens(staker) を読み、報酬 − ガス − LZ 手数料 > 0.05 USD なら shot。
  claimable が半分以下に減ったら「誰かが earmark した」として seen / taken（他者の報酬額＝実際に稼いでいる量）を数える。
- 失うのはガス代と LZ 手数料だけ（gas_only）。

### arb_paper_robinhood（アトミック裁定の新チェーンへの移植）
- 仮説：Robinhood Chain（Arbitrum Orbit、4663）は新しく、Morpho の清算者が340いる（MEV 参加者はいる）が、DEX 間の裁定はまだ取り切られていないかもしれない。
- アドレス：Uniswap/sdks の sdk-core `src/addresses.ts`（V2 factory 0x8bceaa40…937f、V3 factory 0x1f7d7550…2efa、QuoterV2 0x33e885ed…e7）。
  公開 RPC https://rpc.mainnet.chain.robinhood.com を config の providers に追加（rps 2）。
- 稼いでいる主体の確認：公開情報では裁定者の一覧は見つからず（Dune の Unichain 裁定者クエリは結果が期限切れ）。
  そのため bot 自身が「他者の循環裁定」を Swap ログから数える（取引ごとにトークンの出入りを合計し、減ったものが無く増えたものがある取引）。
  → others_arb_tx・others_profit_usd・others_bots（tx.to ごとの回数）。これが少なければ、この bot は「取れない（市場が小さい）」と結論する。
- 未対応：Ramses・Aero（Solidly 型）。others_arb で見えない部分が多ければ次に足す。

## メモリ
- status/services.txt にまだメモリ行が無い（free -m を足したコミットが 11:45 の周回で取り込まれたばかり）。新 bot には MemoryMax（120M・150M）を付けた。
  qd-sync は空きが150MB未満なら有効化を見送る（今回の修正で、見送った分は次の周回で再挑戦される）。

## 次に確かめること
- liq_paper_aave の Polygon の open shot（+29.24）が本物か：HF・担保の値を中継で読み直し、清算されないまま残る理由（担保が清算不可の資産・凍結市場など）を調べる。
- liq_paper_morpho：baseline の内訳（bad_debt の比率）と、新規 shot が出たチェーン。
- keeper_paper_aura：claimable_ok が 0 でないこと、needs_value（LZ 手数料が要るか）、チェーンごとの best_net_usd。
- arb_paper_robinhood：pools > 0、multicall3 の有無、others_arb_tx の量。
- liq_paper_aave の RPC 問題（celo・plasma・fantom）と users 0 の市場。

## 結論
- liq_paper_morpho：infra不足ではなく集計の誤り → 直した（判定は次回）。
- keeper_paper_aura：取れるかは未確定（放置の兆候あり。測定開始）。
- arb_paper_robinhood：取れるかは未確定（他者の裁定量を測ってから判断）。

出典：https://basescan.org/address/0x98ef32edd24e2c92525e59afc4475c1242a30184 、https://fraxscan.com/address/0x98ef32edd24e2c92525e59afc4475c1242a30184 、
https://github.com/aurafinance/aura-contracts 、https://github.com/convex-eth/sidechain-platform 、https://github.com/Uniswap/sdks （sdk-core/src/addresses.ts）、
https://docs.bitquery.io/docs/blockchain/robinhood/robinhood-chain-rpc-chain-id/
