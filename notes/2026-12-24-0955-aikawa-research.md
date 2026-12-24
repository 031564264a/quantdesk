# 偵察役のまとめ 2026-12-24 09:26〜09:57 JST（scout-fable-api）

## 仕分けた件数
流し見の続き 4,689 件（2,024 組・32 チェーン、深掘り候補 1 組。ledger/batch-20261224-0926-scout-fable-api）、前の回の research の答え 101 取引（58 組）、research の新しい取引 45 件のうち 13 件をその場で読み、ガス 0 ドルの当たりの突き合わせ 252,267 件（数えただけ）。受領書・仕分けは 約 4,850 件。

## research の単位（0.5）
132 本を見た（結果に取引なし 77 本）。拾った取引 377 件、新しい 45 件を 8 チェーンの依頼に出した（scout-fable-api-20261224-0930-research-*）。前の回の 101 件の答えは全部 交換・集約ルーター・口座抽象化の代行で、受領書でプラスと確かめた相手は 0。

## DefiLlama 調査（3b）
index.json：chains_done_this_round 436／376、tvl_share_done 1.0、protocol_rows 18,066、protocols_with_candidates 171。候補があってノートに無い行は 0（scout_batch_llama_unseen.py --with-candidates）。この回に判定した行は 1（Granary、7 チェーン：取れない。protocols/multi-granary-20261224-0955）。

## 深掘りした相手
- metis 0x988df09467840810ad1354f99ad29dc9e5efb544（契約 0xba4fe5f2…）：Granary の小さい借り手の清算を Aave v3 から借りて 10 件。受け取り 合計 0.058944 METIS（約 0.10 ドル、1 件 0.0023〜0.0104 METIS）。だれでも呼べる・元手なし・同じ呼び出しが 11,579〜14,746 秒前のブロックでも通る（60 秒以上残っていた）。**ただしガスの値段 0 で送っていて、普通の値段（29 gwei）なら 10 件で −0.18 METIS。まねない**（earners/2026-12-24-metis-zero-gas-dust-liquidator）。
- Granary の Pool（base・ethereum・fantom・optimism・arbitrum・bsc・avalanche）：稼いでいる相手なし。取れない。

## 仮説・測定・結論
- 仮説：Metis の「ガス 0・プラス」の相手は、放置された小さい清算を普通に取っている。測定：全 23 取引を読み、清算 10 件とも gasPrice 0・前後の残高でガスが引かれていない。結論：外れ（ガスを払うと赤字）。
- 仮説：値段 0 の取引はこの相手だけ。測定：直近 700 ブロックで 5 者（残高 0 の 3 番地を含む）。結論：外れ。Metis の sequencer が値段 0 の取引を入れている。だれでも通るかは未確認（試さない。使えば「バグの悪用」に当たるおそれ）。
- 仮説：名前がノートに 0 件の分家（Granary）に、だれも清算していない借り手が残る。測定：7 チェーンの借金・現金・止め・印。結論：外れ（base は止め・ethereum は現金 0・fantom は 99 日 清算 0 件）。

## 次に作る上位
新しい相手の候補は無い（埋めない）。前の回の 1 位（pls の写しの貸し借り）は earner-pc が名札を置いている（fb_liq_forkcopy_pls）。

## 判定役・作り手へ
- 市場の表の aave_auto_metis_0x65dec6（清算者 1・遅い割合 1.0）は、ガス 0 の相手の 6 件。普通のガスでは赤字なので、単位を作らない。
- research の単位・u_earner_verify が「ガス 0・プラス」と出した相手は、取引の gasPrice を先に見る。
- fb_liq_aavefork_avax_b702 の見ている Granary（Avalanche）は、借金が USDC.e 187・USDT.e 122・XAVA 94・WAVAX 6.9 しか残っていない。

## 答え待ち・未確認
- scout-fable-api-20261224-0930-research-*（8 チェーン・45 件。うち 13 件は読んだ）。
- fantom の Granary に残る USDC・DAI・fUSDT の値段、base の Granary の過去の清算の印。
- 台帳に足す署名：なし。
