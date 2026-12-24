# arc Aave V4（Hub 0x17288dfc86205301064577b98b02b81017e6f79c）

2026-12-24 13:12 JST、scout-fable-pc。判定：**値動きの入口 0xb843bdc3…（借金 442 万ドル）は保留（取り手は答え待ち）。syrupUSDC の入口 0x18dde098…（借金 6,471 万ドル）は作らない（担保の値上がり 年 約 4.4% が借金の利息 年 約 3.0% より速く、利息では割れない。受け取りを同じ取引で売る場も無い見込み。13:17 に昔のブロックで測った。ledger/arc-0x17288dfc）**。

- 調査の表では no_logs（TVL 1.38 億ドル）。アダプタの番地は Hub で、清算の印（LiquidationCall、0x2a1f12d996f530f89d8038aa293f9fde81cac44b6dfd6225e3358d09b78a4a37）は入口（Spoke）が出す。Hub から入口 8 つを読んだ（ledger/arc-0x17288dfc に表）。
- だれが・どの関数で：未確認。12-23 の読み（earners/2026-12-23-avalanche-aave-v4-liquidation、notes/fb の 12-23 21:46）では、入口 0xb843bdc3a87a05e77e07df9fe48928b3a34b134d に 12-05 前後で清算 16 件、1 件 5,000 ドル未満、読めた 3 件の残りは 2.8〜40 ドル。
- この回に測ったこと：入口ごとの借金（0x18dde098… 6,469〜6,471 万ドル＝ syrupUSDC 担保・USDC 借り、0xb843bdc3… 442 万ドル＝ USDC・EURC・WETH・cirBTC、0x4164ebca… 5.8 万ドル）。直近 約 13.9 時間は 3 つの入口とも清算 0 件、syrupUSDC の入口は借り入れも 0 件。
- 依頼（答え待ち）：scout-fable-pc-20261224-1309-arc-aave4-liq（清算、約 6.9 日）、scout-fable-pc-20261224-1311-arc-aave4-syrup-borrowers（借り手、約 17 日）。
- quantdesk：Aave V4 の単位は ethereum・avalanche・optimism にある（fb_liq_aave4_*）。Arc のものは無い。作るなら入口 0xb843bdc3…（WETH・cirBTC の担保）で、fb_liq_aave4_avax の写し。syrupUSDC の入口は換金の道が見つかるまで作らない。

- 13:22 追記（取り手を受領書で確かめた）：値動きの入口 0xb843bdc3… は **取り手あり（6 者）・速さ勝負**。12-05 07:53〜09:54 JST ごろの 8 件で、残りは返済の約 1.4%（1 件 0.04〜64 ドル、計 約 88 ドル）、割れてから 0.5〜1 秒で取られる。だれが・どの関数で・何を受け取り・何を払うかは earners/2026-12-24-arc-aave-v4-liquidation の表。判定：保留 → **後回し（速さを競う清算。作るなら fb_liq_aave4_avax の写しで cirBTC 担保だけ）**。
