# 偵察役のまとめ 2026-12-23 22:15〜22:55 JST（scout-fable-pc）

## この回に仕分けた件数
- 流し見の当たり（直近 90 分）：**10,350 件**・2,953 組・36 チェーン → 新しい深掘り候補 0 組（台帳にあり 2,687・小さい 156・公開の入口 33・確かめ済み 77）。
- 受領書の答え（scout-20261223-2200-*）：75 取引・53 組 → 深掘り候補 0。
- 調査の表（llama_survey）：17,648 行を番地で notes・bots・requests と突き合わせ（候補つき 171 行のうち番地がノートに無い 55 行、名前も番地も無い貸し借り 74 行・CDP 29 行）。
- 使っていない印で 12-05 の 10 時間：1 組目 47 個・全チェーンでログ 527 本（131 チェーン中 全部読めた 40・一部 12）、2 組目 51 個・読める 20 チェーンでログ 約 10,000 本。
- 手で読んだ受領書 25 件、昔のブロックの eth_call 約 30 回。
- 合計 約 38,800 件（うち流し見 10,350・調査の表 17,648・印のログ 約 10,500・research の受領書 138）。表は ledger/batch-20261223-2230-fable。
- この回の依頼：scout-20261223-2215-fgather-*（15 チェーン・380 取引）と -fresearch-*（5 チェーン・7 取引）は 22:50 に 18 本の答えが届き、76 取引・51 組を仕分けた（値段待ち 32・公開の入口 12・増えない 7、深掘り候補 0）。ethereum（161 取引）・bsc（139 取引）は答え待ち。scout-20261223-2240-fsigs-*（7 チェーン・16 本）も答え待ち。

## research の単位（0.5）
- 132 本（結果に取引なし 80 本）。拾った取引 331 件、まだ依頼していなかったもの 7 件（arbitrum 2・sonic 2・ink 1・linea 1・optimism 1：ds_scout_xvenue_l2_stables・ds_scout_bridge_thin_swap_earners・ds_scout_bridged_lag_l2）→ 依頼済み・答え待ち。届いていた答え（2110-fresearch・2145-fresearch・2200-research：138 取引・92 組）で差し引きプラスは 3 組、どれも台帳に既にある（CoW の解き手・塵の輪）。

## DefiLlama 調査（3b）
- index.json：chains_done_this_round 361／376、tvl_share_done 1.0、protocol_rows 17,648、protocols_with_candidates 171。
- この回に読んだ行：**cap（ethereum、TVL 約 1.27 億ドル、Lending）＝取れない**（protocols/ethereum-cap）。候補の行（EigenCloud・Maple・M0・Stake DAO・Vesper・Chamber・Ekubo・Snuggle・Phos）は表の中身を読み、どれも利用者の受け取りか既知の相手（0xc0ffeeba…・0xae2fc483…）で、深掘りしていない。
- 名前も番地もノートに無い行の理由：not_evm（Zest・marginfi・Vesu ほか）、adapter_unreadable（Hydration Lending・Sable・Yamato＝別名で既読）、no_address（Kava Lend・Kava Mint＝EVM の外）、no_contract_on_chain（Panoptic・Rysk・Steer・Charm）。

## 深掘りした相手
| 相手 | 手口 | 測った数字 | 速さ・誰でも | 判定 |
|---|---|---|---|---|
| ethereum cap の Lender 0x15622c3dbbc5614e6dfa9446603c1779647f01fc（取り手 0x6566194141eefa99af43bb5aa71460ca2dc90245・0x00e2e97ebd3d7a67910c7f487ee7532b274ff8fe・0xe08d97e151473a848c3d9ca3f323cb720472d015） | 再ステークの委任が担保の貸し出しの清算。割れて 12 時間後から取り分が 0 → 10% へ 2.5 日かけて上がる | 12-05 に 5 件・1 回 20,000 USDC・取り分 6.86〜7.52 ドル（0xa147a0bc…8cd4 ほか）。ガス 290〜330 万（0.0025〜0.0035 ETH）。1・2 件目に残ったのは 0.00037・0.00050 wstETH。11 月は 0 件。借金の合計 1,759 万ドル・健全度 1.24〜5.9 | 誰でも呼べる。待ちが明けて約 12 分（計算）で最初の 1 件、そこから 7 ブロックで 4 者が 5 件取り、10 万ドルで閉じた | **取れない**（取り分がガスと売りの手数料に届く前に取られる。0x7f216501 が 0.9 を割る急落のときだけ読み直す） |
| arbitrum 0x7a004e02177da08df4e4eec15a0f75fb5de6af04（Gravita 型、借金のトークン STAR） | 清算の固定の報酬（20 STAR ＋担保の 1%） | 58 日で 3 件（全部 12-05）。5〜25 秒残っていた。報酬は Safe 0x9304e0c0… に入り、呼んだ 0xcd0a7f6c… には残らない。STAR の発行 約 4,000 枚 | 誰でも呼べる | まねない（小さい・報酬の行き先が呼んだ人でない） |
| pls 0xe3d5de07962ca32a7c19385d38014e5bb57dfd87（TWAP の更新） | 約 900 秒ごとに開く関数 0x9e5702be を呼ぶと TWAP が発行される | 直近 約 9 万ブロックで 742 回・3,391.8 TWAP・5 者。いまは 1 回 0.136 TWAP（約 46 PLS）、ガス 約 380 PLS | 誰でも呼べる。開いた次のブロックで取られる | まねない（いまは報酬 < ガス） |
| celo 0x462fe04b4fd719cbd04c0310365d421d02aaa19e（Mento の USDm／USDC、戦略 0xa0fb8b16ce6af3634ff9f3f4f40e49e1c1ae4f0b） | 準備金の戦略の rebalance | 12-05 の 10 時間で 7 回。呼ぶ 0xaa8299fc… の受け取り 0。プールの客は数 bp の輪の 2 者 | 誰でも呼べる形だが報酬なし | まねない |
| arbitrum 0xd022ba62a6931714982511649d8dd06d75498b83 → 0x0f31d983562aab9184e0df378764f063055577d7（借り手の名簿の未見の行） | flash で ARB／WETH の輪 | 24 時間で 116 回。1 件読んで +0.000268705 WETH・ガス 0.000169705 ETH（0x7757d47b…8431） | 速さ勝負 | 保留（earners/arbitrum-0x0f31d983 を置いた。u_earner_verify の判定待ち） |

## 今回分かったこと（仮説・測定・結論）
- 仮説：ノートに無い大きい貸し借り（調査の表の番地で引く）と、使っていない印には、まだ読んでいない清算が残っている。
- 測定：cap（TVL 1.27 億ドル）は番地が一度も出ていなかった。印 47 個で新しい契約 3 つ。
- 結論：どれも作る候補にならない。cap は「時間で上がる取り分」で、取り合いが損益の境目で起きる（Sky・fxUSD と同じ形）。**大きくて未読でも、取り分が 0 から上がる競りは取れない**と先に見切れる：設定（grace・bonusCap）を読めば 1 分で分かる。

## 次に作る上位（証拠のそろった順）
この回に、黒字・元手なし・換金できる・相手の取引あり、の 4 つがそろった新しいものは **0 件**。前の回までの候補（この回は読み直していない）：
1. Flare の Morpho の FXRP／stXRP（earners/flr-0x415da9a9。見張りは作成済み）。
2. Katana の KAT／avKAT（ledger/katana-0x80e60fe4。avKAT の売り場が未確認で保留）。
3. cap の急落時（健全度 0.9 未満）：相手の取引がまだ無いので作らない。見張るなら Lender の agent(0x7f2165014a477f6aba532000d8088ed64dd1eba1) の 6 番目の値（健全度、1e27 が 1.0）。1 取引で取り消せる形・flash で足りる・受け取りは wstETH。quantdesk に無い。

## 答え待ち・確かめられなかったこと
- scout-20261223-2215-fgather-ethereum・-bsc、scout-20261223-2240-fsigs-*（base・bsc・avalanche・polygon・plasma・monad・arbitrum）。印 ExecutorFeePaid（約 3,100 本）の受け取り先。
- cap：4 か月ぶんの清算の全件数、0xc0ffeeba… の手元の残り、0.9 未満で待ちが無くなるか。PulseChain の PLS のドルの値段。bsc の Tip（0x6b96b83f…）の中身。

## 台帳に足す署名・直し（提案）
- event_ledger に cap の Liquidate(address,address,address,uint256,uint256)＝0x8246cc71ab01533b5bebc672a636df812f10637ad720797319d5741d5ebb3962（Lender 0x15622c3d…）と、Gravita 型の VesselLiquidated(address,address,uint256,uint256,uint8)＝0x39bd24c0cc7c11940a19ed0ec77cf1a6d4ea1149f82d15a064003a7cbda7966a。
- 調査の表の候補（earner_candidates）は「トークンが増えた送り主」なので利用者の受け取りが大半。契約の番地がノートに無い行（tools で数秒）を先に見る方が当たる。

## テスト
- pytest（22:57 終了）：3,085 件通過・4 件失敗・4 件エラー（終了コード 1）。失敗とエラーは前の回と同じ 5 ファイル（test_fb_liq_comp2_base_fd68・comp2_eth_de2a・moola_celo・moonwell_dust_base・test_fb_auction_hai_op）と test_fb_keeper_fxusd_eth の 1 件（この回は触っていない単位）。この回が足したコードは tools/scout_batch_unusedsigs.py とそのテスト 2 件（通過）だけ。
