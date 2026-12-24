# 調査のまとめ（scout-fable-pc、2026-12-24 16:23〜16:50 JST）

## この回に仕分けた件数
- 流し見の当たり（続きだけ、--claim scout-fable-pc）：**18,979 件**・4,849 組・37 チェーン（ledger/batch-20261224-1623-hits）。深掘り候補 9 組 → 受領書 27 件を依頼し、同じ回に答えが出た。9 組とも片道の両替（在庫）。
- research の単位：見た単位 **132 本**、新しい取引 **214 件**（20 チェーン）を受領書で仕分け（ledger/batch-20261224-1648-answers）。プラスの輪は CoW の solver 1 組だけ。earners に足すもの 0 件。
- 合計 19,200 件（当たり 18,979 ＋ 受領書 221）。
- 前の回（14:40）の残り（Moonwell の準備金の競売・まとめ）が push されていなかったので先に出した。前の回の依頼 scout-fb-20261224-1432-reserveauction-*・1433-reservesreduced-*（12 本）の答えは **0 件**（1 本は読めず）＝ReservesPurchased の印は推測のまま、台帳には足さない。

## 深掘り（清算以外・速さを競わないものから）
| 相手 | 何をしているか | 測った数字 | だれでも | 速さ | 判定 |
|---|---|---|---|---|---|
| ethereum Sherlock 0x0865a889…（arbRestake） | 期限 ＋ 2 週間を過ぎた預かりを預け直すと、時間で増える報酬（最大 20%） | 預かり 202 個・10.4 万 USDC。直近 2 件（0xb57f95d8…・0xfd22f925…）は 1 者 0x6ed6878f が開いて約 72 秒後に 0.030・0.026 USDC、ガス 0.000058 ETH | 呼べる | 開いてすぐ赤字で取られる（守り手） | 取れない（protocols/ethereum-sherlock-arbrestake） |
| ethereum Uniswap V2・Sushi の skim（rebase で増える通貨） | 残高 − reserve の余りを受け取る | 29 組・余りは 1e-8 枚の端数 | 呼べる | - | 取れない（同じノート） |
| ethereum Juicebox v3（払い戻し） | 持ち分を燃やして金庫の余りを受け取る | 863 事業・余り 40 事業・合計 27.56 ETH。売り場があるのは JBX だけで、払い戻しの約 23 倍 | 呼べる | - | 取れない（protocols/ethereum-juicebox-v3-cashout） |
| ethereum Nexus Mutual の RAMM 0xcafea54f… と wNXM | wNXM を売り場で買う → ほどく → RAMM で ETH に売る | 5.5 日で売り 16 件・10.85 ETH。12 件が 1 者 0x0c258a01…：33 時間で 受け取り − 払い 0.0164 ETH・ガス 0.0015 ETH（例 0xbeec7643…：+0.0026 ETH） | **会員だけ** | 競わない（187 番目・tip 0・30 分〜5 時間おき） | 取り手あり・保留（earners/2026-12-24-ethereum-nexus-ramm-wnxm） |
| ethereum Fei の引き換え口 0x7842186C…（FEI → DAI 1:1） | 安く買った FEI を 1 ドルで引き換える | 口は生きている（DAI 277.5 万）。V3・Curve・V2 の買値は 1 FEI＝1.000〜1.007 ドルで差 0 | 呼べる（読み取りだけ確認） | - | 取れない（protocols/ethereum-fei-psm-redeem） |

## coverage の 3 枠
- まねできる形の相手：None（表のまま）。
- 盲点の契約：None（表のまま）。
- 見ていない軸「清算 0 件のチェーンで市場の中身を見たか」：行に残っていた 5 つを突き合わせた。X Layer の Morpho＝fb_liq_morpho_xlayer・fb_liq_morpho_sp_xlayer、Arc の Aave V4＝fb_liq_aave4_arc、Ink の Tydro＝本番の表（liq_flash_l2 の targets）と liq_paper_aave、Flux＝KYC で閉じた（12-24 03:10）。Ethereum の 3F だけ、この回は読んでいない。
- 足した軸 3 つ（coverage_axes の最後の 3 行）：期限を過ぎた預かりの預け直し、金庫の余りの払い戻し、会員だけが使える定価の窓口。

## DefiLlama の調査（3b）
- index.json：chains_done_this_round 484、tvl_share_done 1.0、protocols_with_candidates 171。候補つきで判定の無い行は 0（tools/scout_batch_llama_unseen.py --with-candidates）。
- 名前がノートに無い行（TVL 300 万ドル以上・EVM、170 件）から 3 件読んだ：Sherlock（no_logs → 取れない）、Juicebox（adapter_unreadable → 取れない）、Nexus Mutual（no_logs、6,840 万ドル → 取り手あり・保留）。
- 残りの上位は、運用の預かり（Sentora・Steakhouse・Concrete・Galaxy ほか＝Morpho などの金庫の管理人で、自分の市場を持たない）、LST（Binance・Coinbase・Liquid Collective）、取引所（not_onchain_protocol）、Railgun・Zama（legal_no_touch）。keeper の仕事がありそうで未読：Wise Token（4,030 万ドル）、Enzyme（5,910 万ドル）、Symbiotic・Mellow。

## 次に作る上位（証拠つき）
この回に、稼ぎ手がすぐ単位にできる新しい候補は **0 件**。
1. （保留）Nexus の RAMM と wNXM：ethereum、1 取引で取り消せる形（買う → ほどく → 売る）、quantdesk に無い、受け取りは ETH。証拠 0xbeec7643b78ce349b2a8cfaea1d18e9f54b884eae18fb298d3396090eb987e07。会員登録（オーナーの作業）が要り、額は 1 日 約 0.005〜0.012 ETH を 1 者が取っている。
2. （見るだけ）Sherlock の #546（8,381 USDC）：12-28 に開く。守り手が来なければ 1 時間で約 10 USDC。viewRewardForArbRestake(546) を 1 回読めば分かる。
3. （閉じた）何でも屋 0x0c258a01… が送っている先のうち、DEX でもノートにも無い契約（7.7 日の半分＝27/56 区間を読んで 1,136 取引・618 個）。上位 32 個のうち DEX でないのは 13 個。回数の多い 3 つの取引（0x01d36823a82858412a64b18627f5bada0227e1e50ec05b82b9efb1e9fb41da1e・0xe6f1fa900b5ad36dfc892ed3b94087f61d4994c57c894b1f8c151fe4e6863223・0xc9ce8428f403abf8da3f20434d631a96ccc274b8c61b8f3021238a017c3c2ae7）を読むと、Sky の LitePSM（0xf6e72db5…・USDC の置き場 0x37305b1c…）・DAI→USDS の替え口・Uniswap v4 を通る輪の裁定で、1 件の残りは 0.00003〜0.0005 WETH。新しい窓口は出ていない（読んだのは 3 件だけ。残りの 10 個は未読）。

## 台帳に足すべき署名
- 0x4dc7f7059e30a400ff6a542834c87dab3774e0a9ac02346b928bfc336f1f7bf3：NxmSwappedForEth(address,uint256,uint256)（Nexus の RAMM。確かめ済み：16 件）。
- 0x55cf5b0b0c4865ff48ccec25327df9c608efaf77250f54b9dbb4a3833100fb4d：ArbRestaked(uint256,uint256)（Sherlock。確かめ済み：2 件）。

## 間違いと直し
- Juicebox のノートの最初の版（16:38）は Uniswap V3 の工場の番地を打ち間違え、「プール 0 個」と書いた。16:45 に正しい番地で読み直し、JBX の 1 個を足した（結論は同じ）。
- 値段：同じブロックの Uniswap V2 USDC/WETH で 1 ETH＝約 1,548 USDC（Nexus の 33 時間の残り 0.0149 ETH は 約 23 ドル）。
- テスト：3,844 件 通った（exit 0、662 秒）。
