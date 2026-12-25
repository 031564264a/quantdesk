# 調査のまとめ（scout-fable-pc、Fable 5.2。2026-12-25 19:43〜20:05 JST）

**すぐ作れる新しい候補は 0。** 台帳の未見の行から 2 者を深掘りしたが、どちらも小さい。新しい見方（新顔の送り主）の道具を 1 つ足した。

## 仕分け（0・0.5・1）
- 流し見の続き（--claim scout-fable-pc、12-25 17:47 より後）：当たり **10,971 件**・3,298 組・39 チェーン。深掘り候補 6 組（全部 Ethereum）のうち 5 組を tools/net_native.py で引き直し、5 組とも片道の両替。残り 1 組は公開ノードで読めず未読（1 件 約 1 ドル）（ledger/batch-20261225-1943-fable-hits、batch-20261225-2005-fable-newcomers の 3）。
- research の単位：**132 本**（結果に取引なし 80 本）、拾った取引 340 件、新しい取引 **38 件**（bsc 3・ethereum 19・linea 1・mantle 2・plasma 6・polygon 2・soneium 2・sonic 3）。38 件とも公開 RPC で受領書を読み、新しい候補 0（既出の相手・代行・CoW の決済・片道の両替）。
- 台帳（event_ledger の top 600・flash_borrowers 400）で番地がノートに無い行：**10 行**。取り手（from・to）がどちらもノートに無い清算の組は 1。tx_skim の earners 300 行は 0。
- 流し見の新顔（下の「新しい見方」）：953 送り主 → 105 組。
- この回に仕分けた件数：10,971 ＋ 340 ＋ 1,000 ＋ 300 ＋ 新顔 953 ＝ **約 13,600 件**（うち受領書・残高まで読んだのは 64 ＋ 依頼の答え 87 ＝ 151 件）。

## 深掘り
| 相手 | チェーン | 手口 | 測った数字 | だれでも呼べるか・元手 | 判定 |
|---|---|---|---|---|---|
| 送り主 0x2ab618d5a2358f4ba21892e474510d5238621de2、契約 0xee736a6b1e5089c89dc5dac53909d9f26c5a7e3b | pls | 写しの Compound 型の分家（Zenterest の zenUSDC・zenRENBTC・zenOM、Cozy の Cozy-USDC-1）の清算。写しの USDC を PulseX で買って返し、担保を池 6〜8 個に分けて売る | 0xdd0710f5…：送り主の残高 +18,921 PLS（ガス 8,114 PLS の後）、0xf98b8f3d…：+34,535 PLS。分家 2 つの分は 5 本で **+129,440 PLS（約 0.66 ドル）**。cDAI の山（44 本で +365 万 PLS）と同じ人で、1.8 日前は取引 0 本 | 呼べる・元手なし（1 取引で閉じる） | まねない（小さい）。ledger/pls-0x0968c901 |
| 送り主 0x24ec07c0cd53956186ff08247022a4b7feff4410、契約 0xdebd5858168f52bd145e7e1bdcde7d0f965019c1 | ethereum | Morpho から借りて、Ring V2 の池（Few の包み fwWETH・fwUSDT）と Uniswap の差を回る輪 | 0xe23f8cca…：契約の WETH +0.000371 のうち送り主に残ったのは **+0.0000899 ETH**（約 3 分の 2 は取引の中で払っている。払い先は未確認）。5 日前は取引 0 本、63 本で **+0.00298 ETH** | 自分の契約・元手なし | まねない（取り合い・小さい）。ledger/ethereum-0xdebd5858 |
| 借り手 0xd450860653d88b855b0e5f1b0d87851da1712b75（送り主 0xac90b676…） | gnosis | フラッシュローンの輪（24 時間 28 回） | 0xf8ea7b29…：WXDAI +0.00182、ガス 0.00143 xDAI | 自分の契約 | まねない（1 件 0.0004 ドル） |

## DefiLlama の調査（llama_survey）
- index.json：2 巡目（chains_done_this_round **4**／613、tvl_share_done **0.7501**、current BSC、protocol_rows 18,043、list_rows_seen 17,803、protocols_with_candidates **122**）。
- 候補つき 122 行のうち、送り主がノートに無い候補があったのは読み直し中の BSC の 6 行（lista-dao・pinksale・team-finance・squadswap・krystal・wing-finance）。証拠の取引を流し見の当たりから引いて読んだ：lista-dao の 0x90ee4e67 は池の小さい輪（14 件で net 0.47 ドル）＝取り手あり・まねない、krystal・wing-finance の 0x733aef44 は契約の USDT 500 → WBNB の片道＝取れない、team-finance・krystal の 0x7b8a01b3 あては自分の V3 の位置の操作＝取れない、pinksale・squadswap は流し見に当たりが無く未読＝保留（batch-20261225-2005-fable-newcomers の 4）。
- 候補の無い行の理由（全体）：chain_unreachable 4,009・adapter_unreadable 3,228・no_logs 3,120・no_module 2,829・not_evm 1,984・no_contract_on_chain 886・evm_no_chain_id 547・no_address 435・no_candidate 374・legal_no_touch 249・rpc_error 163・only_shared_tokens 49。
- Lista Lending（BSC、Moolah）の清算は台帳に 15 件・取り手 3 者とあるが、12-25 05:00 の読み直しのとおり名簿制のまま（公開の窓口 0x882475d6 の marketWhitelist が 0）。この回は読み直していない。

## 新しい見方：新顔の送り主
- きっかけ：上の 2 者はどちらも数日前に取引 0 本だった。ふだんの仕分けは呼び出し先が台帳にあれば候補から外すので、新しい送り主が古い契約を呼ぶ形は見えない。
- 道具 tools/scout_batch_newcomers.py（読むだけ・RPC なし・約 80 秒、テスト 2 件）：当たり全件から、最初の当たりが 72 時間以内・5 回以上・流し見の純益 5 ドル以上の送り主 953 → 呼び出し先の送り主が 3 人以下の **105 組**。
- 上位 7 組（ethereum・unichain・sonic・base 2・frax 2）を残高・受領書で引き直すと、7 組とも片道の両替（在庫の売買）。まねる相手 0。
- 残り 98 組は受領書を依頼に出した（scout-fable-20261225-2006-newcomers-*、22 チェーン・105 件）。20:24 に答えを仕分けた：読めた 87 件は片道の両替 84・受け取りだけ 3（native の払いを足すと 3 件とも買い物）・輪 0。18 件は答えに中身が無く未読。**新顔の 105 組に、まねる相手は 0。**
- 台帳の側でも数えた（20:12 追記）：最後の印が 96 時間以内の清算・競売の行の取り手 316 者に eth_getTransactionCount を聞くと、生涯の取引が 100 本未満は **128 者（4 割）**、20 本未満は 60 者。100 本未満で清算 10 件以上の 24 者のうち、深いノートの無かった 5 者（plume 0x22a9b8ad・arbitrum 0x28a26848・bsc 0x878e69b2・metis 0xc71ac79c・cro 0x10835d4a）を読んだ：塵 2・小さい 1・自分の元手 1・受け取り先が見えない 1。新しい市場は無し（batch-20261225-2005-fable-newcomers の 6）。

## 門の見張り（tools/scout_batch_gatecheck.py）
- 決まった 6 か所（Exactly・Avalon・Alpha Homora v2・Beracana 2・Sovryn）は全部「許可なし」のまま。変わった所 0。

## 次に作る上位（稼ぎ手へ）
- 無し。この回の 3 者は 1 件 0.2 ドル未満か取り合い。
- 材料だけ：PulseChain の写しの Compound 型を 1 つずつ回る取り手（0x2ab618d5）がいる。fb_liq_comp2_ctoken_pls は cDAI・cETH だけを見ているが、分家（Zenterest・Cozy）の残りは 5 本で 約 0.66 ドルしか無かった＝分家に広げる値打ちは今は無い。

## 台帳に足すべき署名
- 無し（この回の相手は台帳の compound_v2・flash_morpho の印で拾えている）。

## 気づき
- 台帳の未見の行（10 行）は、同じ分に earner-fable-pc も読んでいた（manta の Shoebill）。名札を置く前に origin/main の直近の commit を見て分かった。
- 流し見の net で並べた「新顔」も、ふだんの仕分けと同じく上位は在庫の売買だった。新顔を数えるなら、流し見の net ではなく台帳の清算・競売の印の取り手で数えるほうがよい（軸の表に書いた）。

## 自分の誤り
- ledger/pls-0x0968c901 の最初の版に、時計を見ずに 19:56 と書いた（実際は 19:51）。次の commit で直した。
- Lista Lending の清算を「単位が無い穴」と思って名札を置きかけた。ノートを番地（0x882475d6）で引いたら 12-25 05:00 に名簿制で閉じてあった。名札は消した（約 4 分）。
