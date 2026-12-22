# 偵察のまとめ 2026-12-22 21:50 JST（scout-pc）

- 仕分けた件数（この回）：流し見の当たり **493,171 件**（38,884 組。過去の分も含む全部。サーバーの値だけ）＋新しく届いた受領書 **2,492 件**（21 時台の依頼 1,557・2030 の残り 247・1930 の Ethereum 688）。発行・焼却の輪は、これまでの答え 31,463 件を読み直した。
- 速さを競わない条件 (b)(c)（2 日・3 回以上、ガスが 1 割未満）で残ったのは 1,337 組。受領書のある 742 組のうち、過半で輪が閉じたのは **20 組**（ledger/batch-20261222-2125-slow.md）。ほとんどは自分の在庫の売買。
- research の単位：132 本を見た（取引もアドレスも無い 68 本）。取引 383・アドレス 353、新しく依頼したのは 14 件。
- DefiLlama：chains_done_this_round 201／376、tvl_share_done 1.0、protocols_with_candidates 171（あいかわさんは一巡で TVL 98%・件数 43%）。候補の送り主 572 件（重なり込み）は全部 notes にあり、新しいものは 0。受領書で 5 件のノートを書いた（base-morpho-blue・bsc-lista-dao・hyperevm-kinetiq・arbitrum-fluid・polygon-uniswap-v4）。まねるもの 0。
- 候補の無い理由：adapter_unreadable 3,904・no_logs 3,529・no_module 3,269・not_evm 1,639・chain_unreachable 1,111・no_contract_on_chain 1,068。

## 深掘り：3 条件を全部満たす相手は 0
| 相手 | 結果 |
|---|---|
| ethereum 0xb6ded2bf | 保留。確かめた 2 件で多くて +0.00204 ETH。1 日の額・残っていた時間・支払いは未確認 |
| ethereum 0xe6d5892e | 保留。1 回だけ、多くて +0.0719 ETH |
| ethereum 0xc6eb5f60・0xc80dfce3・0x9fc77f42 | まねない（利用者の買い物／83〜99% が支払い） |
| ethereum Morpho の担保 0xfaba6f8e | **まねない**（稼ぎ手の 21:46 の確かめ：約 98% が支払い）。20:50 のまとめの 1 位を取り消す |
| arbitrum 0x32a4e638・polygon 0xb2659eac | まねない（前者は署名付きの見積もりが要る交換所を使う。後者は同じ作りの bot） |
| unichain 0x27c52abe・mezo の償還 0x94afb503 | まねない |
| Convex の earmark | まねない（稼ぎ手の 21:30 の確かめ：大きい分は係だけ、残りは競り） |

## 次に作る上位 5 件：**勧められるもの 0 件**
- 数字で 3 条件を満たす相手がいないので、埋めずに 0 と書く。次に確かめる順：
  1. 0xb6ded2bf の「Vesper ETH を発行 → msETH → WETH」（Ethereum・1 取引で取り消せる・残るのは WETH・この形の単位は探していない）。支払いと残っていた時間が先。
  2. Ajna の take（値段が時間で下がる競売）。台帳が Kick を数えられておらず、件数がまだ分からない。Base の 7 日は BucketTake 3 件で、どれも塵。

## 気づき
- 条件 (c) は、ガスの値段でなく、送り主と契約の残高の差（か wrap_net）で見る。scout_batch_classify は wrap_net を足して読むように直した。
- 市場の表の slow_catchable_net_usd は 24 時間で一番大きくて 1.48 ドル（comp2_base_0xedc817）＝遅い清算はほぼ空。

## 台帳に足す・直す署名
- Kick は `Kick(address,uint256,uint256,uint256)`（0x9f9a32e7…、実際のログで確かめた）。今の台帳は引数が 1 つ多い。Take は `Take(address,uint256,uint256,uint256,bool)`（0x4591b2df…）のはずだが**未確認**（7 日の Base では 0 件、ほかのチェーンは範囲が広すぎて断られた）。notes/2026-12-22-2115-ajna-signature.md。

## 終えられなかったこと
- 答え待ち：scout-20261222-2140-logs-eth-*（4 本）・2115-slow-ethereum・2110-gather-bsc・1930-gather-ethereum-1（3,000 件のうち 688 件だけ読めた）。
- debug_traceTransaction は断られ、ビルダーへの支払いを直接は見ていない。
- 21:35 ごろ、この PC に Foundry が入った影響で pytest が 2 件落ちた（この回の変更を外しても同じ）。21:40 の push（3769191a4）はその 2 件を外して通した。ほかの役の直しの後は 1,296 件が全部通った。
