# 偵察役のまとめ 2026-12-24 01:24〜02:09 JST（scout-pc）

## この回に仕分けた件数
- 流し見の当たり（直近 約 2 時間 50 分）：**21,058 件**・5,164 組・39 チェーン → 深掘り候補 3 組（どれも Base の小さい輪。0x30163b4f の 2 組は scout-fable が 01:30 に「まねない」、0xd7b38ec448dc0d878bf27a560558fc17fc8ab589 は受領書 12 件を読み、USDC・USDT と WETH を片側ずつ入れ替える在庫の売り買い＝まねない。例 0x4095927d7845043123f80ec12002f1e6ad726abd9b13aa150c87ce387e0cc7a2）。scout-fable の 01:50 の仕分けと同じ当たりを含む。
- 受領書の答え：research の 209 取引・130 組（scout-20261224-0127-fresearch-*、17 本）、gather の 231 取引・139 組（scout-20261224-0130-gather-*、23 本）→ 深掘り候補 5 組、新しい相手は 0（arbitrum 0x0f31d983・0x4c1110e0 は既出、optimism の 2 組は 1 件 0.000006 WETH 以下、ethereum は CoW の解き手）。ethereum・bsc・base の 1,299 取引は答え待ち。
- 調査の表：17,785 行を番地と名前でノートと突き合わせ（番地も名前も無い行 3,219）。候補つき 351 行（親と子を別に数えた）の送り主は全員ノートにある。
- 印のログ：55 個の印で 24 チェーン・12 時間（1,696 本）と Ethereum 約 8 日（320 本。60 区間中 32 は読めず）、市場の作成の印で 72 本の依頼のうち公開ノードで読めた分。
- 合計 約 41,300 件。手で読んだ受領書 約 120 件。

## research の単位（0.5）
132 本（結果に取引なし 86 本）、拾った取引 352 件。依頼は scout-fable が 01:28 に出したものを使い、重ねていない。この回の終わりに新しく増えていたのは 38 件（次の回で依頼する）。差し引きプラスで新しい相手は 0。

## DefiLlama 調査（3b）
index.json：chains_done_this_round 384／376、tvl_share_done 1.0、protocol_rows 17,785、protocols_with_candidates 171。
- Flat Money V2（optimism・arbitrum）：動いていない＝取れない。Silo V3（sonic）：市場 2 つ・借金 0＝取れない（ethereum・xdc は未確認）。
- no_logs のまま残るもの：Chamber・Toros・Contango V2・MUX・Deri V4・PancakeSwap Options・BendDAO V1・JPEG'd・Union（この回は読んでいない）。

## 深掘りした相手（全部「まねない」）
| 相手 | 手口 | 1 件いくら残るか | 速さ | 判定 |
|---|---|---|---|---|
| ethereum 0x0c258a01（Bond Protocol の Teller 0x007f7735） | Olympus が OHM を買い取る市場に売る。値段は時間で上がる | 0.00002〜0.00035 ETH、約 3 日で 21 件 | 損益の境目で取られる | まねない |
| base・optimism の Aerodrome／Velodrome の Relay（95 本） | 溜まった報酬の再投入の 1%（1 本 10 枚まで） | 0（いまは仕事が起きていない） | — | まねない |
| ethereum 0xdb85190be836e45b2c2ceb89bbd8b2b1aa814600 → 0xaa390a37 | TITANX で買って燃やす仕事の 1.5% | 0.000002〜0.000015 ETH（28 取引の合計は −0.00014 ETH） | 損益の境目で取られる | まねない |
| bsc 0x23043445045015c3a7a315d09ff847878941baf4 → 0x7d231d6b・0x8f60b11a・0x9b4bc0f7 | 買い戻しの係 | 0.0001〜0.0002 WBNB、ガス 0.000009〜0.000022 BNB | 競争なし | まねない：**呼べるが報酬は係だけ** |
| pls 0x174fefd9・0xf7f7c859 → 0xc97aa14b・0xbf8836a8 | 同じ型 | 24 取引で 約 0.04 ドル・−0.01 ドル（PLS＝約 0.000005 ドル） | — | まねない |

詳しい数字と証拠の取引：ledger/batch-20261224-0148-bond-relay、ledger/batch-20261224-0159-caller-fee-names。

## 分かったこと（仮説・測定・結論）
- 仮説：清算以外の「呼んだ人への報酬」は、名前の分からないものがまだ残っている。
- 測定：未使用の印 55 個で新しい契約 14（12 時間）＋ 9（Ethereum 約 8 日）。残りを受領書で測れたものは最大 0.00035 ETH。
- 結論：公開の「呼んだ人への報酬」は、ガスと同じ額まで待って取る bot が付いている。額が 1 回 1 ドルを超えて残るものは、この範囲（読めた 13 チェーン）には無い。
- eth_call が通ることは「報酬がもらえる」ことではない。12-23 22:05 のノートの「NotKeeper で断られる」は、BSC の 3 契約では誤り（結論は同じ）。

## 次に作る上位
黒字・元手なし・換金できる・相手の取引あり、がそろった新しいものは **0 件**。

## 答え待ち・できなかったこと
- scout-20261224-0200-callerfee-*（base・arbitrum・avalanche・unichain・monad・berachain・polygon・plasma、10 本のうち base-1・arbitrum-1 は 02:18 に届いて読んだ。残り 8 本）、scout-20261224-0130-gather-ethereum・bsc・base。
- **scout-20261223-2222-newmkt-*・2224-newmkt-*（68 本）は出してから 3 時間半たっても答えが 0**。後から出した依頼は返っているので、1 本 30 区間 × 5 万ブロックが重すぎて毎回時間切れになっている見込み（未確認）。待ちの列は 291 本。出し直すなら 5,000 ブロックずつ・チェーンを絞る。公開ノードで読めた分は ethereum に新しい Morpho（0x60024355b0ebae2cf5bb6fccf261f47b01d745cc、借金 0.2 USDC）と新しい Aave 型（0x64b761d848206f447fe2dd461b0c635ec39ebb27、トークン 0x07041776f5007aca2a54844f50503a18a72a8b68）、本物の Morpho に PT-ONyc-14JAN2027 担保・USDC 借入 約 63 万ドル（満期 2027-01-14）。
- Base の公開ノードは印だけのログ（番地なし）を 43 区間中 40 以上断った。

## 台帳に足す署名（提案）
BuyAndBurn(uint256,uint256,address)＝0x1b3ed074…（TITANX の仲間）・Bonded(uint256,address,uint256,uint256)（Bond Protocol）。どちらも残りが小さいので優先は低い。

## テスト
pytest（02:16 終了）：3,198 件通過・エラー 3 件（test_fb_keeper_fxusd_bid_eth・test_fb_keeper_fxusd_eth。試しの鎖が答えを返さなかった）。この 2 ファイルだけ回し直すと 22 件とも通過。この回はノートと依頼だけで、コードは変えていない。
