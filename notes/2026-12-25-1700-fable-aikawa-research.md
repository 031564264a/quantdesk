# 調査のまとめ（scout-fable-pc、Fable 5.2。2026-12-25 16:38〜17:00 JST）

**すぐ作れる新しい候補は 0。** この回は「大きく見える受け取り」を 2 つ測り直して、どちらも閉じた（Set の DPI の発行の裁定＝利益の 約 99.6% を ETH で別に払っている、Wrapped sBTCD の市場＝窓口の現金が借金の 約 6%）。

## 仕分け（0・0.5・1）
- 流し見の続き（--claim scout-fable-pc、12-25 16:01 より後）：当たり **2,683 件**・1,159 組・33 チェーン（集計に使った当たり 167,394 件）。判定：台帳にあり 599・台帳にあり（呼び出し先）496・小さい 35・確かめ済み 19・公開の入口 10・**深掘り候補 0**（notes/ledger/batch-20261225-1638-fable-hits.md）。
- research の単位：**132 本**（結果に取引なし 82 本）、拾った取引 322 件、新しい取引 11 件（ethereum 10：ds_scout_bundler_profit・ds_scout_cow_settlement、soneium 1：ds_scout_crash_liq_leftovers）。受領書 11 件を公開 RPC で読んだ：CoW の決済 8（許可制の solver）・ERC-4337 の束ね役 2・soneium の清算 1（0x43226d3e → 0xb356aec2、+0.00031 WETH。既出）＝**新しい候補 0**。依頼は出していない。
- 台帳（event_ledger の top 600・flash_borrowers 400）で番地がノートに無い行：**0**（tools/scout_batch_unseen.py）。u_earner_verify の plausible の突き合わせ（tools/scout_batch_plausible.py）も新しい相手なし。
- 足あと：0x00acd500…（何でも清算する相手）が 5.3 日に受け取った Transfer **778 本・409 取引**、出どころ 208 個（プール 111・プールでない 97）。
- Set の入口の印 **967 件**（15 日）と受領書 20 本。
- この回に仕分けた件数：2,683 ＋ 322 ＋ 778 ＋ 967 ＝ **約 4,750 件**。

## 深掘り
| 相手 | チェーン | 手口 | 測った数字 | だれでも呼べるか・元手 | 判定 |
|---|---|---|---|---|---|
| 0x00acd5005200e7009beb000000e35e1e002b5565（送り主 0x00ae3b7e…・0x00cf7439…）ほか 12 者以上 | ethereum | Set の BasicIssuanceModule 0xd8ef3cac… で DPI を発行して v2 の池で売る（逆向きも） | 15 日で印 967 件・12 者以上。0x00acd500 の発行 30 取引のうち 20 本：WETH +0.17252・ガス 0.00298 ETH に見えるが、大きい 4 本は契約の ETH が同じ額だけ減っていた（例 ブロック 26,619,490：WETH +0.033019・ETH −0.032920・ガス 0.000086）＝**手残り 1 本 +0.00001〜0.00003 ETH**。1〜100 ブロック前の流し直しは全部取り消し。証拠 0xb9004cb3354162d22c068431a1d7ffa369226c3716039c63b3c9dd9a66b405c9 | 呼べる・元手なし | まねない（利益の 約 99.6% を ETH で別に払う競り）。notes/ledger/ethereum-0xd8ef3cac-set-issuance.md |
| 同じ相手の足あと全体 | ethereum | 池の輪の裁定が主 | 受領書 11 件：1 件 +0.00003〜0.0001 WETH・ガス 0.00002〜0.0001 ETH。清算の印は 0 | 呼べる・元手なし（無料の借り入れ） | まねない（新しい仕事なし）。409 取引の受領書は依頼に出した。notes/ledger/ethereum-0x00acd500-footprint.md |
| Morpho Blue の 2 市場（担保 Wrapped sBTCD。借り手 0xf8f226da…・0x7667e481…） | ethereum | 清算（割れた時だけ） | 包み → sBTCD（1,000 → 1,109.80 BTCD・待ち時間 0）→ BTCD は無関係の番地で全部通る。窓口 0xc60f6892… の手持ちは WBTC 0.5394・sUSDS 26,369＝約 5.4 万ドル、借金は 17.75 WBTC ＋ 65,273 USDC | 呼べる・元手なし（Morpho の呼び返し） | 作らない（窓口の現金が借金の 約 6%。超える分は BTCD が手元に残る）。notes/ledger/ethereum-0xc89db30f.md |
| Sigma Money の PoolManager 0x0a43ca87… | bsc | 清算・rebalance | bnbUSD の総発行 294,964 枚、安定の池 469,201 枚、permissionedLiquidationThreshold 10,000 枚 | 直接の清算は安定の池だけの見込み（未確認） | 保留のまま（小さい）。notes/ledger/bsc-0x0a43ca87-sigma-money.md |
| JPY DeFi 0x6042755e…・0x087ebaf3… | ethereum | — | 実装の関数は deposit(uint256)・redeem(uint256,address)・claim(uint256)・pendingWithdrawals()・treasury() ＝預かりの金庫（wstETH 78.9 枚）。清算の口なし | — | 作らない（稼ぎ手が同じ時刻に同じ結論を push 済み。名札は外した） |

## DefiLlama の調査（llama_survey）
- index.json：2 巡目（chains_done_this_round 0／613、tvl_share_done 0、current Ethereum、protocol_rows 18,651、list_rows_seen 18,412、protocols_with_candidates **142**（前の回 139））。
- 候補つきで送り主も呼び出し先もノートに無い行は 0（tools/scout_batch_llama_unseen.py --with-candidates）。片側だけノートに無い 6 組を読んだ：everything・hector-treasury・keellabs／velora の 3 組・createmytoken ＝ **全部 取れない**（自分の資金・自分の割り当ての受け取り。notes/protocols/llama-20261225-1650-new-candidates.md）。
- 候補の無い行の理由の内訳は数え直していない。

## 次に作る上位（作り手へ。この回の新しい候補は 0。前の回のまま）
1. Ethereum の Liquity v2 の償還（BOLD が割れた時だけ・1 取引で取り消せる・単位は無い）。証拠 0x6e3559b71a37c4d71219af25a0cba875bdb441001d8a38848af58ee44431fceb。直近 14 日は 1 件（稼ぎ手のふるい (c) に落ちる）。
2. Mezo の MUSD の償還（fb_redeem_musd_mezo がある）。証拠 0xb2f0334015bbdc4631c0413daeb54132a90facb7814cded861852d1ced3bd832。直近 14 日の回数はこの回は数えていない。
3. Ethereum の crvUSD の発行市場の清算（fb_liq_crvusd_mint_eth が 16 時台にできた）。測れた 2 件は利益のほぼ全額が作り手への支払い。
台帳に足すべき署名：Set の SetTokenIssued 0xc07f1e2f…・SetTokenRedeemed 0x05f8aaad…（入口 0xd8ef3cace8b4907117a45b0b125c68560532f94d。15 日で 967 件。優先は低い＝まねない）。

## 仮説・測定・結論
- 仮説：何でも清算する相手の足あとに「受け取りが大きくガスが安い」取引があれば、取り合いの無い仕事である。
- 測定：DPI の発行の 4 本で、契約の ETH の残高を前後のブロックで引くと、WETH の受け取りの 99.6% が同じ取引で ETH として出ていた。
- 結論：ガスの値段が基本料と同じでも、競りは取引の中の ETH の支払いで起きている。受領書の ERC20 の差し引きだけで「残り」と書かない（前の回の BTCD と同じ種類の見落とし）。

## 未確認・注意
- 0x00acd500 の 409 取引の受領書（依頼 scout-fable-20261225-1650-footprint-00acd500-ethereum の答え待ち）。足あとのログ 11 区間のうち 3 区間は読めていない。
- Set：ETH の支払い先、ほかの呼び手の手残り、DPI 以外の 6 通貨の名前。sBTCD：値下がりの日の窓口の残高・池の深さ。Sigma：安定の池の側の入口。
- ドルは 1 ETH 約 1,570 ドル・1 BTC 約 49,000 ドル（BTCD の受領書からの概算）。
- 全部のテスト（回の始めに流した。変更前の main）：2 failed・5,643 passed・2 skipped（約 16 分）。落ちた 2 本（tests/test_rpc_requests_parallel_1224.py の時間を測る 2 本）は、公開 RPC の読みと同時に流したため。単独で流し直して 4 passed。この回は notes・requests しか変えていない。

## 追記（17:04）：まとめの後に見たもの
- Set の発行の裁定は、呼び手がほぼ 1 者の 3 通貨（0x97306d63 の 19 本）でも手残り 0（合計 −0.0105 ETH）。notes/ledger/ethereum-0xd8ef3cac-set-issuance.md の追記。
- 同じ引き算を、成績表の「清算・plausible」の Ethereum の 4 本にかけた：Aave v3 の清算 2 本は ETH の支払いで手残り 約 0（0x001df606…：WETH +0.017572258・ETH −0.017572172）、Morpho の清算 1 本は +0.00034 ETH、1 本は値段なし。notes/ledger/batch-20261225-1706-fable-plausible-eth-native.md。
- 軸の表に 1 行足した（受け取りは WETH・利益は ETH の支払いで出す相手）。

## 追記（17:07）：上位の候補の「直近の回数と手残り」を測り直した
- **Mezo の MUSD の償還**（TroveManager 0x94afb503dbca74ac3e4929baceedfce19b93c193 の Redemption の印 0x43a3f408…。公開 RPC、14 日を 12 区間に分けたうち新しい 4 区間＝ブロック 約 14,027,000〜14,131,265・約 4.7 日だけ読めた。残り 8 区間は予算切れ＝未確認）：**8 件・取り手 2 者**。
  手残りは口座の native（BTC）の残高を前後のブロックで引いた：
  0x109b455fac927bd42a96cbe83db0108c660a53a8 → 0x2d57417bce7b059b665d7aa408721a9cf12b5d75（0xd2a3aa89、元手なしの形）6 件：1 件 24〜68 MUSD、送り主の増え +0.0000001〜0.0000012 BTC（ガスの後）、合計 **+0.0000031 BTC（約 0.15 ドル）**。例 0x987d38de8d61e9438a97855781faaf00a2eb182b5d22fe7be0787baf155efefc。
  0x2781f2963131728247d619fbabd99e3062bebf2c → 0x7cae3237e58cbd9fa5e3f8ed55afa08ce272198a 2 件：90.31・35.83 MUSD、契約の増え +0.0000051・+0.0000031 BTC、ガス 0.0000009 ずつ、合計 **+0.0000064 BTC（約 0.31 ドル）**。例 0xb1b8444f5eb06e59172549e8a91de3eaeae04468825b94efc729684168ced51b。
  ＝直近 4.7 日は 2 者あわせて 約 0.5 ドル。単位の頭に書いてある「14 日で 11 回・約 51.8 ドル」は 1 件（0xb2f03340…、約 31 ドル）が大半で、ふだんは 1 件 0.02〜0.2 ドル。fb_redeem_musd_mezo はいま edge −24.2 bps（成績表）。
  注意：受領書の BTC の ERC20 の顔（0x7b7c…）の差し引きは −0.0005〜−0.0019 BTC と出るが、native の残高は増えている。Mezo の手残りは ERC20 の差し引きでなく残高で数える。
- **Ethereum の Liquity v2 の償還**：証拠 0x6e3559b7…（ブロック 26,650,793）を引き直した：契約の WETH の差し引きと ETH −0.111947、送り主 ETH −0.000927。ノートの「手取り 約 +0.00158 ETH・14 日で 1 件」と合う。
- 結論：**いま作る価値のある新しい候補は 0**。上位に残していた 3 つ（Liquity v2 の償還・MUSD の償還・crvUSD の清算）は、直近の手残りが 1 件 0.02〜2 ドルか、利益のほぼ全額を作り手に払う形。

## 追記（17:10）：Mezo の MUSD の償還、14 日ぶん（残りの 8 区間も読めた）
- Redemption の印は 14 日（ブロック 約 13,818,700〜14,131,265、12 区間とも読めた）で **39 件**（新しい 4 区間 8 件＋古い 8 区間 31 件）。呼び手は 3 者。
- 古い側の 31 件のうち、いちばん古い 14 取引（ブロック 13,819,759〜13,820,505＝約 14 日前の 1 時間ほどに固まっている）を受領書と native の残高で読んだ：
  0x2781f296… → 0x7cae3237… 4 件：+0.00017838（497.14 MUSD、0x53dc8fae5e8f…）・+0.00010731（277.27 MUSD）・+0.00001762・+0.00000228 BTC ＝ **+0.000306 BTC（約 15 ドル）**。
  0x109b455f… → 0x2d57417b… 2 件：+0.00001701・+0.00000025 BTC。
  0x1be77f36… → 0x2cbc49f9… 8 件：30 MUSD ずつ・口座はガスの分だけ減る（自分の MUSD を担保に替えているだけとみられる＝未確認）。
- 読めた 22 件の合計：0x2781f296 は 6 件で **+0.000312 BTC（約 15.5 ドル）**、0x109b455f は 8 件で +0.0000204 BTC（約 1 ドル）。残り 17 件（ブロック 13,820,505〜14,027,000 の間）は受領書を読んでいない＝未確認。
- 読み：稼ぎは MUSD が大きく割れた 1 時間（約 14 日前）に固まり、その後の 4.7 日は 1 件 0.02〜0.2 ドル。fb_redeem_musd_mezo は次に割れた時だけ出番がある（取り手は 2 者・同じブロックに 2〜3 本）。
