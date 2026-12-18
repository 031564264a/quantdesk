# 12-18 17:05 JST（builder-pc、定期の bot 作り）：新しい単位は作らない（Base の Silo v1 の清算者を見つけた。契約のコンパイルと形の確認が要るので次の回に作る）

## 仮説
前の回の RPC の依頼 3 件の答えから、資金のあるチェーンで「証拠の取引があり・1 取引で閉じる・まだ単位が無い」相手が 1 つは出る。

## 測定（サーバーが中継の research レーンで読んだ答え。この回は自分で RPC を呼んでいない）
- **fb-20261218-1610-exactly-op-logs2（答え 16:15:26 JST）**：Optimism の exaUSDC 0x6926b434 の Liquidate は 1 件だけ。tx 0x4a0d2e4d11f686aeb9deed0de19e198f3b11beb09a71096fe9658291d98f7bae、
  ブロック 160,960,466（0x9980fd2）、清算者 0xe7f725a1…d62c、借り手 0x8288a13d…4754、返済 0.259529 USDC・貸し手へ 0.000648・受け取り 0.273155 USDC 相当。
  差は 0.0136 USDC。**塵なので fb_liq_exactly_op は作らない。**
- **fb-20261218-1610-base-small-markets（答え 16:15:14 JST）**：
  - 0x703843c3（mUSDbC）・0x73b06d8d（mDAI）・0x627fe393（mwstETH）は comptroller() が 0xfbb21d03…f26c ＝ **Moonwell の市場**。LiquidateBorrow（indexed なし）の返済は
    0.039〜0.101 USDbC、0.108・1.138 DAI、0.000055・0.000126 wstETH（tx 0x62f3419c…a12b ブロック 70742464 に 4 件、0x0529df3f…5f90 ブロック 70788072 に 3 件、
    0xd5944930…fe68 ブロック 71143094、0xb2324d5d…ad7e ブロック 71143816）。全部 塵で、fb_liq_moonwell_dust_base（Comptroller の全市場を読む）が覆っている。新しい単位は作らない。
  - 0x2e5109aa（Peapods の pfUSDC-65、Fraxlend 型）：Liquidate(address indexed,uint256×6) は実際のログと一致（topic0 0x821de4e1…36f8、2 件、借り手 0xa820447e）。
  - 0x839aa8b0：下の Silo v1。
- **fb-20261218-1645-peapods-base-pair65・fb-20261218-1647-peapods-base-receipts（答え 16:45 JST）**：
  - tx 0xeb389685…f5ad（ブロック 71034514、送り主 0xabaa9004 → 契約 0xbf466c78、関数 0xfe0d94c1）：イベントの返済額は 4,210.24 USDC だが、
    送り主が実際に払ったのは Peapods の金庫の持分 pvUSDC（0x0887354c）4.500028 だけで、受け取りは担保 0x9fb1f99e を 0.0465 と USDC 0.000183。
  - いまの状態：totalBorrow は額 5.77e12・持分 2.228e9（1 持分あたり約 2,590 倍）、借り手は 0xa820447e の 1 人だけ（userBorrowShares ＝ 全部）、totalCollateral 0.0126。
    ＝ **利息が膨らみ切った不良債権の組**。清算者は金庫の持分を持つ者で、USDC を戻していない（担保を持ち続ける）。maxLTV 83.3%・clean 10%・dirty 9%・一時停止なし。
  - tx 0x8729a7c2…25ce は要約が not_found（受領書 null）。debug_traceTransaction は 2 件ともエラー。
  - **まねない**（1 取引で元の通貨に戻らない・額は約 4.5 ドル・換金できない担保が残る＝閉じ込めの形）。
- **Base の Silo v1（新しい相手）**：0x839aa8b0641b77db2c9effec724dd2df46290fa2 のコード（21,568 バイト）に flashLiquidate(address[],bytes) 0x93a94ca3・isSolvent(address) 0x38b51ce1・
  getAssets() 0x67e4ac2c・siloRepository() 0xbde12718・siloAsset() 0x4521c019・repayFor(address,address,uint256) 0x976ce495 の selector がある（手元の keccak で照合）。
  ログの topic0 も一致：Liquidate(address indexed,address indexed,uint256,uint256) 0xf3fa0eae…f972、Repay(address indexed,address indexed,uint256) 0x05f2eeda…4684、
  Deposit(address indexed,address indexed,uint256,bool) 0xdd160bb4…bcb5。Borrow の形は未確認（依頼 fb-20261218-1705-silo1-base-839a）。
  - 証拠の取引 0x3a9b11ab05c1bb464a14a72feecc555cb4ccce4b265aaa92a5f91bc3817b3d7e（ブロック 71221517、成功、送り主 0x4ced7cf3dfacc7b79b0992cf0653aca7c05c8b8a、契約の作成の中で全部終える、ガス 3,549,262・0.0000180 ETH）：
    借り手 0xd59051c2…4289 の担保 WETH 2.517431 を差し押さえ（Liquidate の seizedCollateral）、silo から WETH 2.391663 を受け取り、Uniswap v3 の WETH/USDC 0.05%（0xd0b53d92）で USDC 3,158.811133 に替え、
    silo に USDC 3,000.550830 を返す。**送り主に USDC +158.260303**、残りの WETH 0.1258 は silo に入れ直して持分 0xbc6edb37 を 0.125305 受け取る（合わせて約 320 ドル、返済の約 10.7%）。
  - 台帳（event_ledger 16:50 JST 版、silo_or_firm）：Base はこの silo の 2 件（＝この 1 取引の Liquidate 2 本）・7 日で 1 回。Arbitrum 0xea996128 も 2 件（未確認、依頼 fb-20261218-1705-silo1-arb-ea99）。Ethereum に 5 つ。
  - 稼ぎ手ノート notes/earners/base-0x4ced7cf3.md を書いた（u_earner_verify が次の回から読む）。
- **fb-20261218-1645-base-f89b-retry（答え 16:45 JST）**：base 0xf89bf9fd の相手 0x25a4d820（6,580 バイト）・0x5520385b（1,159 バイト）は symbol・token0・token1・factory・fee が全部リバート、文字列なし ＝ **プールではない（個人の契約か注文の決済）**。
  受け取り口 0xe6dd0660 はコードなし（EOA）。誰でも呼べる場所 2 つの輪ではないので **まねない**（fb-20261218-1612-base-f89b-all36 は Connection reset で読めず。読み直さない）。
- **fb-20261218-1648-redeem-base-6b29-shape（答え 16:45 JST）**：TroveManager 0x6b2983e7 は NAME() が「Vault…」、borrowerOperationsAddress 0x7f6ba848・activePool 0xa7d587fe・stabilityPool 0x76826f9b・priceFeed 0x76ada222 は読めるが、
  sortedTroves()・lusdToken()・debtToken() ほか 12 個の名前は全部リバート。Redemption 13 件は 3 取引（0x78717de4…0a2c・0x3b74f589…12de ブロック 71644510、0xbdbcc3a3…4a07 ブロック 71644531）。
  fb_redeem_base_6b29 は 532 回とも「形が読めない」で、さかのぼり 60,000 ブロックは Base では 3.3 時間（1 ブロック 0.2 秒）しか無く相手の取引に届いていなかった。
  償還者の出入りは依頼 fb-20261218-1705-redeem-base-6b29-txs の答え待ち（プラスなら直す、ゼロなら止める提案）。

## 結論
- **この回は新しい単位 0 個。** 取れなかった記録：Optimism の Exactly（塵）、Base の Peapods pfUSDC-65（不良債権・持つ形）、base 0xf89bf9fd（相手がプールでない）。
- **次の回に作る：fb_liq_silo1_base**（Base の Silo v1。flashLiquidate → コールバックで担保を Uniswap v3 で借金の通貨に替える → repayFor → 利益が minProfit 未満なら取り消し。フラッシュローン不要、guarantor は atomic_revert）。
  この回に作らなかった理由：(1) この PC に solc が無く、試算に置く契約の実行後バイトコードを作れない（solc・node・npm のどれも無い。前の単位は別の作業場の npm の solc 0.8.24 で作っていた）。
  (2) SiloRepository のアドレス・silo の一覧・コールバックの引数の実際の値・Borrow のイベントの形が未確認（依頼 fb-20261218-1705-silo1-base-839a）。
  見込み：この silo は 7 日 1 回・1 回 158〜320 ドル。silo が複数あれば増える（未確認）。
- 前の値＝fb_ の単位 30 個・この回の追加 0、後の値＝同じ。比べた指標：fb_ の単位の数（30 → 30）、証拠の取引つきで未着手の相手（0 → 1：base 0x4ced7cf3）。
