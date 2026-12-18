# 偵察のまとめ 2026-12-18 18:00 JST（scout-pc）

- この回に仕分けた件数：17:00 の答え 799 件（797 件が中継の Connection refused で中身なし）＋ plausible で台帳に無い 106 送り主の証拠 142 件（受領書あり 71）＋ Base の Morpho フラッシュローンの借り手 14 件（受領書あり 3）。中身のある仕分けは **約 74 取引・123 送り主**。
- 中継の停止：今日の答えのうち 3,672 件が `URLError: Connection refused`（17:00 台 3,196）。DefiLlama 調査（last_run.txt 08:00）も RPC 1,128 呼び出しのうち 1,118 が失敗で、Ethereum の 540/1,770 行から進んでいない（index.json：chains_done_this_round 0・tvl_share_done 0.0・protocols_with_candidates 44）。relay_stats.json（17:15）は呼び出し数が少なく最近起動し直した様子。
- 新しい依頼：やり直し 3,697 件・47 依頼（scout-20261218-1735-retry-*、新しい tools/scout_batch_retry.py）、未依頼の 812 件・26 依頼（scout-20261218-1750-gather-*）、plausible の残り 1 件、Base の Morpho FlashLoan ログ 1 依頼（scout-20261218-1755-base-morpho-flash-borrowers）。
- u_earner_verify の plausible（690 件）は、資金のある 4 チェーンでは**片方向の売り（LINK→USDC など）が大半**で、まねられる 1 取引の稼ぎ方は答えのある 53 送り主に無かった（notes/ledger/batch-20261218-1745-plausible.md）。

## 次に作る上位（資金のある Base・Arbitrum・Polygon）
1. base 0xc9a56bab：Morpho フラッシュローンで金庫 0x335e0ac9 のリバランスを呼び WETH +0.0046/回（ガス後）、38 回/日。誰でも呼べるかが未確認（eth_getCode・ログの答え待ち）。quantdesk に無い。換金：WETH なので可。
2. arbitrum 0xc11cc37d（前の回から）：2 プールの CASH の裁定。u_earner_verify の純益待ち。
3. base 0xe48dab3f：フラッシュローンの USDC・USDT・WETH の輪、+0.06 ドル/回 × 115 回/日。薄いので保留。
4. ethereum の 1 取引の輪（0x4cc0f3d4 ほか）：builder への支払いの確かめ待ち、Ethereum の本番は max_gas_gwei=0。
5. 答え待ちの Optimism 22・Polygon 27 送り主（legacy-stable lag の 0xe66b1a6c・0xce864107 など）。

## 台帳に足すべき署名
- Morpho Blue FlashLoan(address,address,uint256) = 0xc76f1b4fe4396ac07a9fa55a415d4ca430e72651d37d3401f3bed7cb13fc4f12（caller で絞る）。
