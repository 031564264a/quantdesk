# monad の Euler V2（調査の表では TVL 約 1.26 億ドル・rpc_error で未読。単位なし）

2026-12-24 01:45 JST、scout-fable-pc。読んだのは公開ノード（tools/rpc_quick.py）。きっかけは依頼 scout-20261223-2240-fsigs-liq-monad-0 の答え（12-05 に Liquidate(address,address,address,uint256,uint256) が 2 本、番地がノートに無い金庫）。

## どの番地を読んだか
- 金庫 0x1e4d67c666c2ccf27a0af980fe6c8e0f05ac8949（eUSDC-5）の beacon の置き場（0xa3f0ad74…3d50）→ 工場 **0xba4dd672062de8feedb665dd4410658864483f1e**。EVC は 0x7a9324e8f270413fa2e458f5831226d99c7477cd。
- 工場の getProxyListLength()＝178、getProxyListSlice(0,178) の全金庫に symbol・asset・totalBorrows・cash・decimals を Multicall3 で聞いた（ブロック 133,349,493 ごろ）。

## 測ったもの
- 借金のある金庫は 178 のうち 31。大きい順：eAUSD-17 0x4a798ef3… 10,753,336 AUSD（担保 egAUSD-1、清算の LTV 82.5%）、eAUSD-16 0x9e350064… 3,499,400（evUSD-2、91%）、eUSDC-12 0x1905eddf… 1,259,074 USDC（**eFXRP-1、68%**）、eUSDC-17 0x06047833… 1,170,090（PT-USDat-14JAN2027、91.5%）、eWMON-6 0x7b4bcaea… 583,095 WMON（eshMON-2 94%・eUSDC-7 80%）、eWMON-7 127,785、eWMON-5 100,207、eUSDC-7 0x5792753b… 36,976 USDC。残りは 1 金庫 3,300 以下。ステーブルの借金の合計は約 1,670 万ドルで、9 割は「同じ値動きの担保」（利回りつきのドル）。
- 清算の印（上の 8 金庫だけ・5,000 ブロックずつ）：直近 150,000 ブロック（133,199,001〜133,349,000、約 14 時間）は 30 区間のうち 24 が読めて **0 件**。12-05 の底（127,965,000〜128,024,999）は 12 区間のうち 9 が読めて **2 件**（どちらも eUSDC-7、担保 eshMON）。読めなかった区間は依頼 scout-20261224-0137-monad-euler-liq-*（答え待ち）。
- 12-05 の 2 件の受領書：
  - 0x23fd8b74f8568a40c9e5ce8d8a2e2aa5aacd630c755cd2041b947458970848a6（ブロック 127,991,408、送り主 0x51972d96…、契約 0xdc3e7a8663d0f94b9f27d4c04d40063553a3fa65、関数 0x3ba792fc）：返済 8,200 USDC、担保 717,168 shMON → 1,187,860 WMON。うち 1,187,455 WMON を 2 つのプールで売って 8,200 USDC にし、残りは **404.41 WMON が 0xd8686b58… へ、0.4165 WMON が契約へ**（1 WMON 約 0.0069 ドルなら約 2.8 ドル）。ガス 0.506 MON。
  - 0x167c7d24057a032df0a5f7782bdd631d87af57ba0c41ec6f5a52ecf751fb1d17（ブロック 127,991,405、送り主 0x23dfb094…、契約 0x57015c6b3961a73cf5620b4661aa79839f774ee7、関数 0x303bd359）：返済 15.606428 USDC、契約に 2,262.29 WMON と 0.000156 USDC。USDC の出どころのプール 0x188d586d… は USDC が減っただけなので、native の足がある（手取りは未確認）。ガス 0.290 MON。
- 残っていた長さ（相手の from・to・data をそのまま前のブロックで eth_call）：8,200 USDC の件は 1 ブロック前だけ通り、2 ブロック前からは取り消し（0x0b4cb199）。15.6 USDC の件は 2 ブロック前まで通り、3 ブロック前から取り消し（0x3b77f101）。1 ブロックは約 0.3 秒＝**窓は 0.3〜0.7 秒**。金庫の liquidationCoolOffTime は 1 秒、maxLiquidationDiscount は 15%。
- 取り手は少なくとも 4 契約（0xdc3e7a86・0x57015c6b と、12-05 の小さい金庫の 2 件で使われた 0xd32edf66）。

## 判定
取り手あり・**保留（まねるなら eUSDC-12 の FXRP 担保だけ）**。
- 誰でも呼べる（Euler の liquidate は許可なし）。1 取引で取り消せる形（担保を売って返す）。受け取りは WMON・USDC で売り場あり（12-05 に 118 万 WMON を 1 取引で売れている）。
- ただし割れてから 1〜2 ブロックで取られ、8,200 ドルの清算で残りは約 2.8 ドル（0.03%）＝割引が付き始めた瞬間に取る速さ勝負。借金の 9 割は値動きの同じ担保で、ふだんの日は 14 時間 0 件。
- 値動きのある大きい市場は eUSDC-12（FXRP 担保・借金 126 万 USDC）だけ。ここの借り手の健全度はまだ読んでいない（借り手の一覧にログが要る）。
- Monad は live/limits.yaml に無い（本番に出せない）。うちに Monad を見る単位は 0 本。型は fb_liq_euler_arb_0a1e・fb_liq_euler_base_c64f と同じ。
