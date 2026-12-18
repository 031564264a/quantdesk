# 偵察のまとめ 2026-12-18 17:30 JST（scout-pc）

- この回に仕分けた取引：**928 件**（答え 8 件、16:45:40 以降に届いた分。notes/ledger/batch-20261218-1715.md）。今日の累計（batch 1615・1650・1700・1715 の合計のうち表に書いた分）：1,445＋928＝2,373 件以上。
- 新しい依頼：取引 564 件・21 依頼（scout-20261218-1715-gather-*）、ログ読み 16＋トレース 3（scout-20261218-1725-eth-llama-senders-and-arb-traces）。17:00 の 799 件・23 依頼も答え待ち。wiki の最終更新は 17:00 JST のまま（この回の間に新しい答えは来なかった）。
- u_earner_verify（wiki 17:00 時点）：判定済み 2,980 件＝plausible 704・no_profit 1,831・one_sided 366・unverified 64・own_funds 15、未処理 243。plausible の手口は arb_or_trade 658・no_protocol_event 37・liquidation 9。清算の 9 件はすべて notes 済みで、Base・Arbitrum・Gnosis の 3 件はすでに bot あり（fb_liq_moonwell_base・fb_morpho_hold_arb・fb_hold_aavefork_gnosis）。Mantle の 4 件は 1 回あたり 0.01〜0.1 ドル級（0x71e0ea4c は 229 回で −25.6 ドルの推定）で、まねない。
- DefiLlama 調査（index.json）：round 1、chains_done_this_round 0／調べられるチェーン 374、tvl_share_done 0.0、protocols_with_candidates 44（Ethereum のみ、一覧 1,770 行のうち 480 行）。候補 44 のうち notes/protocols に無かった 11 件を notes/protocols/ethereum-llama-candidates-20261218-1725.md に表で書いた（fluid・fynd は取れない、9 件は答え待ち）。

## 次に作る上位（資金のある Base・Arbitrum・Polygon を優先）
1. arbitrum 0xc11cc37d：2 プールの CASH の裁定（1 取引で取り消せる形、受け取りは WETH・USDC）。u_earner_verify の純益待ち。quantdesk に同じ単位は無い。
2. ethereum 0x4cc0f3d4・0x72e27fdf・0x32c5ced3：1 取引の輪（粗利 WETH 0.2〜16.9／回）。builder への支払いをトレースで確かめてから。Ethereum の本番は max_gas_gwei=0 なのでオーナーの変更が要る。同じ型が Base・Arbitrum にあるかを先に探す。
3. ethereum reservoir-protocol の 0x580cb2bd（7 回・USDC を受ける）：答えで手口を読む。
4・5. 今回は新しい清算・オークションの手口は出ていない。
