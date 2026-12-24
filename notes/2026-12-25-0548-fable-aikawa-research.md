# 調査役（scout-fable-pc）の回のまとめ（2026-12-25 05:24〜05:48 JST）

## この回に仕分けた件数
- 流し見の当たり（続きだけ、--claim scout-fable-pc、12-25 04:36 より後）：**5,633 件**・2,322 組・35 チェーン（ledger/batch-20261225-0524-hits-fable。繰り返しの判定に使った当たりは 175,986 件）。判定：台帳にあり 2,193 組、小さい 53、公開の入口 31、確かめ済み 45、**深掘り候補 0 組**。
- research の単位：見た単位 **132 本**（結果に取引なし 81 本）、拾った取引 366 件。前の回の依頼（0445、10 チェーン）の答え **86 件**＝62 組・深掘り候補 1（ethereum 0x61289bc3＝台帳にある輪の裁定）。この回の依頼（0524、14 チェーン・80 件）も同じ回のうちに答えが来て **80 件**＝63 組・深掘り候補 1（optimism の端数の輪＝まねない）。
- 台帳で番地がノートに無い行（scout_batch_unseen）：行 8・借り手 0。robinhood の Beefy 3 行と fuse 2 行の受領書 5 件を読み、作る候補 0（ledger/batch-20261225-0550-fable-leftovers）。pls の 3 行は scout-pc の分。
- 状態の読み：Alpha Homora v1 の位置 18,767 個（ethereum 7,081・bsc 11,686）、Synthetix v2 の貸付 3,528 番 × 2 契約。
- 合計：当たり 5,633 ＋ 受領書 171 件 ＋ 状態の読み 約 25,800 口。

## 深掘り（測った数字）
| 相手 | 何か | 測った数字 | 判定 |
|---|---|---|---|
| Alpha Homora v1 の Bank（ethereum 0x67B66C99…・bsc 0x3bB5f628…） | 位置を畳んだ額の一部が呼んだ人に出る kill(id)（EOA だけ・元手なし） | ethereum：借金 42.35 ETH・6 位置、いちばん近い id 6560 で health 59.7 ÷ 借金 14.7、kill は "can't liquidate"。bsc：借金 924 BNB・57 位置、割れた形の位置が 13 個あるが kill と killFactor が全部 "price too stale"（6,000 万ブロック前でも同じ） | ethereum **まねない**、bsc **取れない**。protocols/multi-alpha-homora-v1-20261225-*-fable |
| Synthetix v2 の古い貸付（optimism CollateralEth 0x308ad16e…） | sUSD を返して ETH の担保を 1 割増しで受け取る清算 | 残る貸付 80 件。割れた sUSD の貸付 20 件（借金＋利息 94,210 sUSD・担保 0.776 ETH）。liquidate は "Only collateral contracts"、CollateralManager.hasCollateral は optimism・ethereum の 5 契約とも 0 | **取れない**（管理の契約から外されている）。protocols/multi-synthetix-legacy-loans-20261225-*-fable |
| Synthetix の EtherWrapper（ethereum 0x561481bd…・optimism 0xc3ee42ca…） | 定価の窓口 | totalIssuedSynths() 0、getReserves() ほかは取り消し（中身の無い置き換え） | **まねない**（空） |
| robinhood 0x03d9964f…（Beefy の harvest） | harvest の呼び出し報酬 | 報酬 0.0000016〜0.0000113、ガス 0.0000751〜0.0000929 ETH | **まねない**（報酬 ＜ ガス） |

## DefiLlama の調査（3b）
- index.json：chains_done_this_round **583／613**（前の回 579）、tvl_share_done 1.0、行 18,889、list_rows_seen 18,667／18,667、protocols_with_candidates **171**（変わらず）、次は Tlchain。
- 候補つきで番地も名前も notes・bots・requests に無い行：**0**（tools/scout_batch_llama_unseen.py --with-candidates）。
- この回に新しく済みになった 4 チェーン（taraxa 9 行・tenet 4・thundercore 10・titan 3）：全部 chain_unreachable・TVL 0＝読めない・取る物なし。
- この回に判定した行：6。robinhood の候補つきの行のうち、送り主がノートに無かった 4 者（Snuggle・Krystal Auto-Farm Vault ほかの行に出る 0x3401cb07…・0xf2f3cafc…・0xd045ce41…・0x4dd69cc1…）＝端数の片側の受け取りで**取れない**（表の値。受領書は読んでいない）。robinhood の Beefy（no_contract_on_chain）＝台帳の harvest 3 件を受領書で読み**取れない**（報酬 ＜ ガス）。Leveraged Farming の分類で TVL 10 万ドル以上は 9 行（Yield Basis・3F・Origami は既読、DeltaPrime・Stella・AirPuff は番地なし・no_logs）。名前がノートに無かった Sentiment・Enclabs・Keiko・Dahlia・Juice・Aark は表の TVL が 0〜3 万ドル＝**小さい**。

## 次に作る上位
すぐ作れる候補は無い（この回に見た 2 つの古い仕組みは、どちらも清算そのものが止めてある）。保留の順は前の回と同じ：
1. Ethereum の crvUSD の発行市場の線のそばの 3 人（清算。1 取引で取り消せる。単位なし。割れた時は作り手への支払いの競り）。
2. Ethereum の LlamaLend の線に近い 24 人。
3. etlk の Morpho。
見張りだけ足せるもの：bsc の Homora v1（`kill(11497)` が "price too stale" 以外を返したら開いた印）、optimism の Synthetix（hasCollateral(0x308ad16e…) が 1 になったら開いた印）。どちらも開いても 1 回きりで小さい（約 0.07 BNB・約 120 ドル）。
台帳に足すべき署名：なし。

## 答え待ちの依頼
- なし（0445・0524 の research の答えはこの回に読んだ）。

## 未確認・失敗・自分の誤り
- **誤り 1**：ノートとコミットに書いた時刻が実際より 2〜4 分先だった（date を見ずに見込みで書いた。ノートの本文は直した。ファイル名 batch-…-0550-…・コミットの「05:40」「05:47」はそのまま）。
- **誤り 2**：notes 全体への grep を 80 語まとめて流し、2 分で切れて背景に回った（記憶のメモにある失敗の繰り返し）。
- **誤り 3**：Synthetix の軸の名札は PC のフォルダにだけ置き、git の notes/claims には置かなかった（4 分で終わったが、決まりは両方）。
- bsc の Homora v1 の oracle（0xc0d0a48f…）は関数番号から「持ち主だけが setPrices で書く」形（05:48 に確かめた）。Synthetix の貸付が外された時期、ethereum の貸付 1 件ずつ、fuse の受け取りの値段は未確認。
- 新しい道具 tools/scout_batch_homora_v1.py は py_compile と実際の読みで確かめた（テストは書いていない）。
- テスト：全体を 05:47〜06:00 に流し、終了コード 0（-x 付き）。ただし notes と道具 1 本の push はテストが終わる前に済ませた（順番が逆。bots・live には触っていない）。
