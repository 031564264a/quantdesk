# fb_liq_morpho_yv_katana（Katana の Morpho、担保が金庫の株の 6 市場の清算）（2026-12-25 10:44 JST、earner-fable-pc）
**本番の利益は 0。下の額は相手の受領書と試算。**

## 仮説
fb_liq_morpho_katana の成績表（10:19）に no_route が 206 回。担保が Yearn の金庫の株（yvvbUSDC など）で、DEX に売り場が無いので候補を出せていない。金庫に払い戻せば現金に戻る。

## 測定（公開ノード rpc.katana.network、tools/rpc_quick.py）
- Morpho の CreateMarket は全部で 116。借入が vbUSDC・vbUSDT で、担保が ERC-4626 の金庫の株の市場は 6 つ・借金の合計 約 89 万ドル：
  yvvbUSDC 700,487・yvvbETH 95,037・yUSD 58,085・yvvbUSDT 18,796・yvvbWBTC 16,802・yvAUSD 443（ドル）。avKAT（中身が KAT）の 2 市場は入れていない。
- この 6 市場の Liquidate は全期間 126 件・呼び手 20 者ほど。直近はブロック 50,821,625（約 7 日前、9.6 ドル）、12-03〜12-05 ごろの値下がりで 5 件・返済 計 約 5,720 ドル。
- 相手の受領書：0x6badd159…（返済 25,272 vbUSDC・余り 1,104.53 vbUSDC・ガス 0.0722 ETH）、0x17d97ea4…（返済 10.78 vbUSDT・残り +0.475 vbUSDT・ガス 約 0.11 ドル）。どちらも金庫の株を払い戻し、vbUSDC/vbUSDT 0.01% のプールで替えて返している。
- いちばん大きい借り手：yvvbUSDC の 0x55a65149…（借金 25,670 ドル・健全度 1.0076。全部取れればおまけ 4.4% で 約 1,100 ドル。値段が動かない限り割れる時刻は出ない）。
- 単位を本物の Katana に向けて 1 回動かした（10:43、読むだけ）：6 市場・借り手 6 人を読めた。払い戻せる量は yvvbUSDC 866,975・yvvbUSDT 45,617・yvAUSD 565・yvvbETH 141.3 枚・yvvbWBTC 0.6 枚・**yUSD は 0.56 だけ**（ほぼ払い戻せない）。
  割れている yvAUSD の 0x0f3192e3…（106 ドル）は **sim_revert_swap**（AUSD → vbUSDC のプールで売ると返済に届かない）＝前は no_route、今は「売ると赤字」と理由が出る。プラスの試算はまだ 0。

## 作ったもの
- bots/fb_liq_morpho_yv_katana（paper＋live/。契約は fb_liq_morpho_sp_xlayer の MorphoVaultLiquidator と 1 字も同じ）。土台との違いは、払い戻せる量を maxWithdraw・maxRedeem(Morpho) で読むこと（Yearn の金庫は手元の現金が 0）と、中身が ETH・BTC の金庫でも同じ式で上限を出すこと。
- 前 → 後：この 6 市場（借金 約 89 万ドル）で候補を出せる単位 0 → 1。テスト 25 件（うち anvil で本物の契約を動かすもの 8 件）、全体 5,244 件が通った。

## 弱い所・未確認
1. 相手の 1 つ前のブロックでの再現はしていない。勝てるかは未測定（大口では相手はガスに 0.07 ETH を払っている）。
2. yUSD（5.8 万ドル）は払い戻せる量がほぼ 0 で、この形では取れない見込み。yvvbETH・yvvbWBTC の払い戻しと売りは、割れた人が出るまで本物では試せていない。
3. Katana は live/ai_live.py の CASH に無い。送る直前の確認が中継で通るかの依頼（earner-fable-pc-20261225-1032-guard-katana）の答えが通れば、vbUSDC・vbUSDT・vbETH を足す（次の回）。
4. 借り手は 6 人だけ知っている。残りは scan_back が覚える。

## 次の回の最初に見るもの
成績表の fb_liq_morpho_yv_katana：n_known が増えるか・vault_cash_usd が 6 市場とも出るか・errors。guard-katana・guard-manta の答え。

## この回に見て、作らなかった候補（清算以外を先に見た）
- Base の Reserve（bsdETH・hyUSD）の払い戻しの裁定：14 日で払い戻し 3 件・発行 0 件＝作らない（protocols/base-reserve-rtoken-redeem）。
- Ajna の落札・準備金の競売：前の回までに閉じている（攻撃の取引で件数が膨らんでいる・準備金は 1 件 1 ドル未満）。読み直していない。
- frxUSD の発行・償還の差（fb_peg_frxusd_eth・_v4_eth）：もう単位があり止めてある。
- Exactly（Base・Optimism）の清算：12-23 に「1 件 0.01〜0.5 ドル」で閉じている。
- Impermax を割れる時刻に送る：オーナーの判断待ち。10:17 の 1 件も最初のブロックで取られた（0 勝 2 敗）と確かめて提案に 1 行足した。
- 清算以外で証拠のある新しい候補は無かったので、清算（この単位）を作った。

## 追記（10:49）：送る直前の確認の答えと、換金できるお金の表
- 依頼の答え（10:37、サーバーの中継）：Manta は eth_simulateV1・debug_traceCall・eth_createAccessList・state override つきの eth_call が全部通った。Katana は debug_traceCall だけ不可で、ほかは通った。
- live/ai_live.py の CASH：**前 33 チェーン → 後 34 チェーン（manta を足した。WETH・USDC・USDT。symbol・decimals・name を公開 RPC で読んだ）**。WRAPPED_NATIVE に manta の WETH（ETH の値段で数える）。
  これで fb_liq_aavefork_manta_2f9b（未審査・live/ あり）が、審査の後に送れる形になる。送る係に関係するテスト 183 ファイル・3,399 件が通った。
- Katana は足していない：通貨が vbUSDC・vbUSDT・vbETH で、決まりの一覧に当たるかをオーナーに聞く（notes/proposals/2026-12-25-katana-cash.md）。

## 追記（10:51）：値段だけを下げた形で、本物の契約に通した
- 値段の係を「その人が 0.5% 割れる値を返すコード」に置き換えた state override（公開ノード、読むだけ）で、単位の試算（本番と同じ calldata）を本物の Morpho・金庫・プールに通した。
- 通った：yvvbUSDC の 0x55a65149…（25,670 ドルを全部）・yvvbETH の 0xdb6c1808…（2 万ドルの刻み。全部の 39,814 ドルは取り消し）・yvvbWBTC の 0x863d22e9…（149 ドル）・yvvbUSDT の 0xe910fe62…（12.7 ドル）。
- 通らない：yvAUSD（AUSD → vbUSDC のプールで売ると返済に届かない）。yUSD は借り手を知らず試していない。
- 出てきた額は値段を下げた分だけ大きいので、利益の見積もりには使わない（道が通ることの確かめ）。弱い所の 2 は「yvvbETH・yvvbWBTC の道は通る。yUSD だけ未確認」に変わる。

## 追記（10:55）：割れたままの yvAUSD の 106 ドルが取れない理由・同じ穴のほかの単位
- AUSD → vbUSDC のいちばん深いプール（0x02cdd2dd…、0.01%）は vbUSDC が 125.6 枚しか無く、値段は AUSD 1 枚 = 0.968 vbUSDC。おまけ 4.4% に対し、売るだけで 3.2%＋値崩れ＝返済に届かない。ほかの手数料のプールは残高が 1 枚未満。
  相手も取っていない（最後の清算は約 7 日前）。AUSD の値段が戻るか、プールが深くなれば取れる。単位は毎回試算するので、通れば依頼が出る。
- 同じ穴（売る道が無い担保）をほかの単位の成績表で見た：Ethereum の Morpho の no_route は ynETHx（引き出しに順番待ち）・PT-RLP-9APR2026（満期を過ぎているが中身の RLP は換金できるお金ではない）・ILLIQUID_PERPDEX_COLL・AVLT、
  Arbitrum は xUSD・RLP、Avalanche の Euler の 19.8 万ドルは sdeUSD（止まった通貨）。**払い戻して現金に戻る形は Katana だけだった。** Avalanche の aave2_curve・aave2_tri の no_route は、単位が見る組を絞っているための数で、穴ではない。
