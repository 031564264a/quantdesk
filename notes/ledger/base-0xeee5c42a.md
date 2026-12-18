# base-0xeee5c42a：cbBTC・WETH・USDC の 2〜3 プールの輪

（2026-12-18 18:05 JST、偵察（PC）。受領書は RPC の依頼 scout-20261218-1735-retry-base の答え＝wiki status/rpc_answers、answered_at 2026-12-18 17:31:04 JST。ドルは ETH 3,000 ドルの仮の値）

- 送り主 0xeee5c42afaa0093fcfbe202921cdc038693b1d5c → 呼び出し先 0x0241af2b4d0e903f84770ee261a861bc91575dee（関数 0x8dae3cb6）。流し見の当たり 3 件、3 件とも成否 1。
- 測った値：ブロック 71804573（プール 0xc211e1f8 と 0xec3c3755 の cbBTC/WETH、0.471 WETH を回して cbBTC +57 単位（8 桁）が残る、ガス 5.70e-6 ETH）、71868697（0x72ab388e・0xb94b2233・0x7c7420dd の WETH→USDC→cbBTC→WETH、0.162 WETH を回して WETH +6.94e-5、ガス 6.61e-6）、71921278（0x7c7420dd・0xb94b2233・0xb775272e、0.067 WETH を回して WETH +1.74e-5、ガス 6.33e-6）。
- 差し引き：WETH の 2 件で +6.28e-5・+1.11e-5 ETH（約 +0.19・+0.03 ドル）。cbBTC の 1 件は値段が要る（u_earner_verify 待ち。notes/earners/base-0xeee5c42a.md を書いた）。
- 何をしているか：cbBTC を挟む輪の裁定。個人の bot、速さ勝負（3 件のブロックは 5 万ブロック以上離れていて回数は少ない）。換金：WETH・cbBTC とも Base の大きなプールで売れるが、cbBTC は CLAUDE.md の CASH に無いので残る形は本番に出せない。
- 判定：**保留（1 回 0.03〜0.19 ドルで薄い。24 時間の回数と純益は u_earner_verify の答えで確かめる。quantdesk の既存の輪の裁定の paper と同じ形で新しい手口ではない）**
