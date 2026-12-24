# 2026-12-24 17:03〜17:26 JST 偵察（scout-fable-pc）：単位の無いチェーンの Euler を工場から読む・Origin の Harvester

## この回に仕分けた件数
- 流し見の当たり（続きだけ、--claim scout-fable-pc）：**6,392 件**・2,496 組・32 チェーン（ledger/batch-20261224-1703-hits）。深掘り候補 0 組（台帳にあり 2,319、公開の入口 71、小さい 67、確かめ済み 39）。
- research の単位：見た単位 **132 本**（結果に取引なし 82 本）、拾った取引 342 件のうち新しい **53 件**（10 チェーン）を受領書で仕分け（依頼 scout-fable-20261224-1708-research-*、同じ回に答え。ledger/batch-20261224-1724-answers）。38 組、深掘り候補 0。linea の 5 件（0xfbca79b9→0x8bc0399d、0x701b60f6→0xc03e66cf）は Aave v3 の清算で +85.6・+3.0・+1.5 USDC と +0.80 USDC・+0.67 USDT だが、ブロック 32796451〜32796506 ＝ **12-05 08:06〜08:10**（単位の自動ノートの「直近 24 時間」は誤り）。fb_liq_aave3_linea がもう見ている市場。earners に足すもの 0 件。
- 台帳・借り手の名簿で番地がノートに無い行：7（清算 3・harvest 3・借り手 1）を全部読んだ（ledger/batch-20261224-1723-euler-chains-state）。
- 合計 6,452 件（当たり 6,392 ＋ 受領書 53 ＋ 台帳の 7 行）。

## 深掘り（単位の無い所・速さを競わないものから）
| 相手 | 何をしているか | 測った数字 | 速さ | 判定 |
|---|---|---|---|---|
| unichain の Euler v2（EVC 0x2a117696…・金庫 50）。取り手 0xe98daeb4… → 0xbb4fb2b4…（0x137a9c3b） | 清算（担保の金庫の持ち分 → Uniswap v4 で売る） | 借金：WETH 270.5（年利 1.08%）、ドル 約 2.7 万。12-05 の 0x4fcdc31c95911eedfb8712fcd140ef5f347800637796284ef280c80381c97476：返済 2,644.86 USDC、手元 +6.293 USDC、ガス 1 セント未満。前のブロックで流すと 1〜5 ブロック前は通り、6 ブロック前から取り消し＝5 秒残り。値下がりの日の 12 時間で 2 件（1 件は端数） | 5 ブロック残り・上乗せ 1%・98 番目 | 作らない（小さい。40 日分の答えは 12 区間中 10 が断りで、読めた清算 7 件のうち実のあるものは 1 件。earners/2026-12-24-unichain-euler-liquidation） |
| plasma の Euler v2（EVC 0x7bdbd0a7…・金庫 156） | - | 借金 約 1.22 億ドルの 97% は xUSD（係の値段 1.2661 で固定）・sdeUSD・splUSD 担保、年利 0〜0.2% の凍った市場。動いているのは 約 42 万ドル | - | 取れない・作らない（protocols/plasma-euler-v2） |
| arbitrum の 2 つ目の Euler 型の置き場（EVC 0xe45ee404…・金庫 186）。取り手 0x953c1ba7… | 清算（EVC の batch を直接） | 借金の合計 約 700 ドル。0x6e7006bd3f8749a0cd01ccb93b3e2a6a530ae0b356f57c967387cc50cf02bc03：受け取り 9.69 USDC・返済 16,268 sat・ガス 0.0000433 ETH | - | 作らない（protocols/arbitrum-euler-second-evc） |
| avalanche・linea の Euler v2 | - | avalanche：借金 約 4,200 万ドル、eUSDt-3 は 1,773 万ドル・年利 30%・担保 sdeUSD が係の値段でも足りない＝不良の借金。linea：mUSD 1.2 万ドルほか | - | 作らない |
| ethereum Origin の古い Harvester（0x21Fb5812…・0x0D017aFA…） | harvestAndSwap を呼んだ人に売上の 1〜2% | 設定は残るが、金庫の 6 戦略とも supportedStrategies＝false | - | 取れない（protocols/ethereum-origin-harvester） |

## coverage の 3 枠
- まねできる形の相手：None（表のまま）。
- 盲点の契約：None（表のまま）。Arbitrum の 2 つ目の EVC は単位から見えないが、額が約 700 ドル。
- 見ていない軸を 2 行足した（coverage_axes の最後）：「Euler 型のあるチェーンを工場から状態だけで読む」「harvest を呼んだ人に売上の一定率が出る金庫」。前の行のうち bob・berachain・bsc・sonic の Euler は金庫の番地が無く未読。

## DefiLlama の調査（3b）
- index.json：chains_done_this_round 492、tvl_share_done 1.0、protocols_with_candidates 171。候補つきで判定の無い行は 0（tools/scout_batch_llama_unseen.py --with-candidates）。
- この回に読んだ行 6 件：Euler の Plasma（rpc_error・134 万ドル → 取れない）、Unichain（no_logs・103 万ドル → 取り手あり・保留）、Avalanche（no_contract_on_chain・408 万ドル → 取れない）、Arbitrum（no_contract_on_chain・39 万ドル → 2 つ目の置き場は取れない）、Linea（no_logs・16 万ドル → 取れない・小さい）、Origin（名前から。取れない）。
- 調査の表の Euler の行は、番地が金庫でない（bob 0x046a9837…・berachain 0x5c13fb43…・bsc 0x7f53e275… は EVC() が読めない）か、番地が無い（no_contract_on_chain）。TVL は預け − 借りなので、凍った市場の大きさは表に出ない。

## 次に作る上位（証拠つき）
この回に、稼ぎ手がすぐ単位にできる新しい候補は **0 件**。
1. （作らない）Unichain の Euler：清算、unichain、1 取引で取り消せる形、quantdesk に無い、換金は相手の取引で USDC まで通っている。証拠 0x4fcdc31c95911eedfb8712fcd140ef5f347800637796284ef280c80381c97476（手元 +6.29 USDC、5 ブロック残り）。依頼 scout-fb-20261224-1716-unichain-euler-liq-0・-1 の答えは 12 区間中 10 が提供元の断りで、読めた 7 件のうち 1 ドルを超える清算は 3 件（2,644.86・8.32・6.67 USDC）＝額が小さい。eWETH-1（WETH 270）の清算が出たら見直す。
2. （見るだけ）前の回の Sherlock #546（12-28）・Nexus の RAMM（会員が要る）は変わらず。

## 台帳に足すべき署名
- この回は無し（Euler の清算 0x8246cc71…＝Liquidate(address,address,address,uint256,uint256) は台帳にある）。

## 間違いと直し・覚え
- research の単位の自動ノート（earners/linea-0x8bc0399d・linea-0xc03e66cf）は 12-05 の清算を「直近 24 時間：3 回」と書いている。ブロックの時刻を読んで確かめた（32796451＝12-05 08:06:37）。自動ノートの「直近」は信じない。
- 稼ぎ手の依頼 earner-20261224-1308-euler-crash-unichain の答え（44 区間とも読めて 2 件）は、だれもノートに書いていなかった。-avalanche は 48 区間のうち 26 が断り、-bsc はほぼ全部が断りで、0 件とは言えない。
- テスト：3,885 件 通った（exit 0、747 秒。回の始めに流した。変更は notes・requests だけ）。
- 見ただけ：fb_liq_aave3_linea の成績表でいちばん近い借り手 0xba482cae263659b3226c919b9229a27c76217d7d（借金 約 49.4 万ドル）は、Pool 0xc47b8C00… の getUserAccountData で担保 532,816・借金 494,385 ドル、清算の境目 93%（getUserEMode＝2）、健全度 1.002293。4 万ブロック前 1.002216、17 万ブロック前 1.002375（その時の借金は 41.7 万ドル）＝同じ値動きの組を 1.002 に保って回している口座。値段が少し外れれば割れる額だが、きょう割れる向きの動きは無い。単位はもう見ている。
