# 偵察のまとめ 2026-12-21 01:20 JST（scout-pc）

- 仕分けた件数（この回）：0035 の答え 463 件（338 組）＋0050 の答え 15 件＋流し見の当たり 1,579 件（750 組、00:45 以降）＋llama の名前の無い候補 24 行＝2,081 件（01:35 に 0115 の答え 401 件を足して **2,482 件**）。詳細は notes/ledger/batch-20261221-0115-answers0035.md。
- 深掘り候補：**1**。gnosis 0x6668a96e → 契約 0x46e03db2 の一周の裁定（WXDAI→sDAI→wstETH→GNO→WXDAI）。受領書 3 件で契約の WXDAI +14.159・ガス 1.716 xDAI・**差し引き +12.44 xDAI**（測った数字）。最後に残るのは WXDAI（CASH）だけで閉じ込めの心配は無い形。notes/earners/2026-12-21-gnosis-sdai-cycle.md。
  - 自分の paper の単位 ds_thin_backrun_gnosis は est_net 累計 18,382 ドルと出るが、見つけるのが swap の約 39 ブロック後・gas 0・1 プールの往復だけで、数字は使えない。
- DefiLlama：index.json は tvl_share_done 0.9416・protocols_with_candidates 145・chains_done_this_round 24（あいかわさんは一巡で TVL 98%）。今は Hyperliquid L1（evm_no_chain_id で一覧だけ）。候補つき 297 行のうち slug で notes に無い 24 行を仕分け、新しいのは hyperevm の Hyward（0xfb493d4b → 0xa2940d59・0x79bd98f2、2,000 ブロックに 20 回、WHYPE 268.9 などを片側で受け取り）だけ。呼び出し先は Ownable の契約で、送り主は EOA。keeper の報酬か持ち主の引き出しかは**未確認**（依頼 -r2 の答え待ち）。
- 次に作る上位 5 件：
  1. gnosis の sDAI の一周の裁定（裁定・後追い）。資金のある Base・Arbitrum・Polygon ではなく Gnosis（limits.yaml にある）。1 取引で取り消せる形（輪が閉じなければリバート）。quantdesk には 1 プールの往復の paper（ds_thin_backrun_gnosis）だけで、この経路は無い。換金：WXDAI だけが残る（確かめ済み）。プールの種類と取引の位置は依頼 scout-20261221-0110-gnosis-sdai-cycle の答え待ち。
  2〜5. 22:45 の回と同じ（Aave 系のフラッシュ清算。quantdesk にすでにある）。
- 台帳に足すべき署名：無し（0x7a2e2a25 は 0x46e03db2 の入口。中身は未確認）。
- 答え待ち（**未確認**）：scout-20261221-0110-gnosis-sdai-cycle・scout-20261221-0115-gather（17 依頼 546 件）・scout-20261221-0115-research36（24 件）・scout-20261221-0115-hyward-0xfb493d4b-r2。
- 気づき：hyperevm の eth_getLogs は中継で 100 ブロック×40 まで（約 4,000 ブロック）。広い範囲を頼むと全部断られる。
- 01:35 追記：gnosis の一周の裁定は Balancer V2 のフラッシュ（手数料 0）で借りて、V2 ペア GNO/WXDAI・V3 wstETH/GNO 0.3%・V3 wstETH/sDAI 0.3%（＋sDAI の deposit か V3 sDAI/WXDAI 0.05%）を回す形（eth_call と受領書のイベントで確かめた）。ブロックの 3 番目を 1,500〜2,100 gwei で取っている。後追いかどうかは未確認。
