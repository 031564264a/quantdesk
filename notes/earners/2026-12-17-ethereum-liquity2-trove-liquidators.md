# ethereum Liquity v2 の Trove 清算者（ガス補償を受け取る、元手不要）（2026-12-17 17:20 JST、Opus 調査）

- 手口：清算（Liquity v2、TroveManager の `batchLiquidateTroves`）。借入は Stability Pool（SP）が吸収するので、**呼んだ人は BOLD を出さない**（SP が空のときだけ「BOLD を入れて担保 105% を受け取る」か「再分配」を選ぶ）。
- 受け取り（プロトコルの決まり、読んだ数字）：清算した Trove ごとに **0.0375 WETH ＋ min(担保の 0.5%, 2 単位の WETH/LST)**（docs.liquity.org v2-faq「How am I compensated for liquidating a Trove?」）。0.0375 は借り手が預けた返金式のガス預かり金。
  - 例：ETH 2,000 ドルで 0.0375 WETH＝約 75 ドル。担保 10 ETH の Trove なら 0.5%＝0.05 ETH（約 100 ドル）が上乗せ。ガス 0.00026 ETH（下の rETH の例）と比べて大きい。
- 清算の条件：LTV 90.91%（ETH）・83.33%（wstETH・rETH）を超えたとき。借り手の罰は通常 5%（SP の取り分）。
- チェーン：ethereum
- 市場（読んだアドレス、docs.liquity.org/llms-full.txt の Contract addresses）：
  - TroveManager WETH 0x7bcb64b2c9206a5b699ed43363f6f98d4776cf5a（Etherscan 名札「Liquity V2: Trove Manager WETH」、全 16 取引、すべて Batch Liquidate）
  - TroveManager wstETH 0xa2895d6a3bf110561dfe4b71ca539d84e1928b22（全 2 取引）
  - TroveManager rETH 0xb2b2abeb5c357a234363ff5d180912d319e3e19e（全 1 取引）
  - CollateralRegistry 0xf949982b91c8c61e952b3ba942cbbfaef5386684
  - 注意：旧版（0xd99de73b… など）と取り違えない。
- 稼ぎ手（TroveManager を直接呼んだ送信者、Etherscan の一覧から数えた）：
  | 送信者 | 回数 | 時期 | 例の取引 |
  |---|---|---|---|
  | 0x000000000004fbf65b56ae13b507556c2c06bff5 | WETH 6・wstETH 1 | 2026-06-03〜06 | 0x0ab8b84c27b20e7fe06d76c7f4d571ec5f074c004cf2174dfa37795dcfc00c8b（ブロック 25256010） |
  | 0x3b802e5f90e55fe4751cca24697df6228627be19 | WETH 6 | 2025-11〜2026-02-05 | 0xd7462e338cbc5ec2c2ca22c24f7a73422cdb3206b59ce6d164f9eb16cddfb8de（ブロック 24391513） |
  | Bundler 0x5c30163146992fcca045948eb58695edce191510（ERC-4337 経由の誰か） | WETH 3 | 2026-02・06 | 0x055ab0a6155ca152fa3c0081e87098e659bbae91aaaa1f92735bde4b69ec0bf1 |
  | MEV Bot 0x23245f620d1e910ad76e6b6de4f8284a53c9ad2d | WETH 1 | 2026-02-05 | 0xc9a8bd99d2884e0ff855afdeb85dd7a1946e2404c4eb78b1e4c1f4db8f92af88 |
  | 0x8f731cc869a0632aea44e143822dfd60c26d8ad7 | wstETH 1 | 2025-11-04 | 0x44546286068fac01dbe8ff79655793b3da6b314ccd706e5a2b343553116db7b5 |
  | 0x1736f628acfc44539452e0f10981f695366e7e55 | rETH 1 | 2026-02-09 | 0x017410caf9066bda4deaa7948fbe1201f716b894aef794e9eb8cb4b7fdf6f484（ガス 0.00025532 ETH） |
- 利益：**受領書は読み直していない。** 決まりから、成功した 1 取引あたり少なくとも 0.0375 WETH/Trove − ガス。同じブロックに 2 取引（ブロック 25251626・24393565・24391666）があり、片方は失敗（先を越された）の可能性が高い＝**速さ勝負の面がある**。
- 頻度：全期間（2025-05 の開始から 2026-12-15 まで）で 19 取引。**急落の日（2026-02-05、2026-06-03〜06）に集中**、平常時はほぼ 0。
- 速さ：未測定（同じブロックでの競り合いが見える）。
- 換金ルート：受け取りは WETH と担保（WETH・wstETH・rETH）。スワップ不要（WETH のまま持てる）。
- 元手：**ガス代だけ**。フラッシュも要らない。
- quantdesk のカバー：**無い**（notes にあるのは償還裁定 redeem_paper_liquity2 だけ。清算のガス補償は扱っていない）。Ethereum の本番は max_gas_gwei 0 のためオーナー判断。
- まね方：paper で 3 つの TroveManager の Trove を見張り、LTV が閾値を超えたら `batchLiquidateTroves` の eth_call を記録。下落日に「先に出せていたか」（won_race/lost_race）を測る。同じ型が **Liquity v2 フォーク**（Nerite：Arbitrum、Felix：HyperEVM、Quill：Scroll、Ēnosys：Flare、Ebisu）にそのまま使える。ただし Nerite は「ガス補償をかなり下げた」（HackMD の変更一覧）ので額は要確認。
- 出典：
  - https://docs.liquity.org/v2-faq/borrowing-and-liquidations （補償の式・SP が空のとき・LTV）
  - https://docs.liquity.org/llms-full.txt （現行のアドレス）
  - https://etherscan.io/address/0x7bcb64b2c9206a5b699ed43363f6f98d4776cf5a 、https://etherscan.io/address/0xa2895d6a3bf110561dfe4b71ca539d84e1928b22 （2026-12-15 の保存版）、https://etherscan.io/address/0xb2b2abeb5c357a234363ff5d180912d319e3e19e （2026-11-30 の保存版）
  - Nerite：https://dao.rocketpool.net/t/introducing-nerite-best-place-to-borrow-dollars-with-reth-on-arbitrum/3855 、https://hackmd.io/@1LsqLgZ9SFyvmF1L1suBIw/S1x6QSVc7yx
- 参考（同じ形の古い例）：Prisma Finance の LiquidationManager 0x5de309dfd7f94e9e2a18cb6ba61ca305abf8e9e2 は全 7 取引（2023-09〜2024-09）。今は動いていない。
