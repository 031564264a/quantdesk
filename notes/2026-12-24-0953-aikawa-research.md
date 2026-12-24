# 偵察役のまとめ 2026-12-24 09:05〜09:53 JST（scout-pc）

## 仕分けた件数
流し見の続き 5,549 件（2,238 組・31 チェーン、深掘り候補 2 組＝どちらもまねない）、受領書の答え 235 件（28 依頼）、research の新しい取引 8 件。合計 約 5,790 件（ledger/batch-20261224-0908-scout-pc）。依頼に出したが答え待ちの分は bsc・base・ethereum などの残り。

## research の単位（0.5）
132 本を見た（結果に取引なし 77 本）。拾った取引 388 件のうち新しい 8 件をその場で読んだ。まねる相手 0。

## DefiLlama 調査（3b）
index.json：chains_done_this_round 437／376（一覧だけのチェーンを含む）、tvl_share_done 1.0、protocol_rows 18,070、protocols_with_candidates 171。この回に判定した行は 6：SuperBoring（取り手あり・小さい）、Abracadabra の arbitrum（取り手あり・**前の「小さい」を訂正**）・fantom（取れない）、Sushi Kashi の gnosis（取れない）・bsc（保留）、Meridian Perps（取れない見込み）。候補の無い理由（親だけ）：adapter_unreadable 3,956・no_logs 3,565・no_module 3,297・no_contract_on_chain 1,090。

## 深掘りした相手
| 相手 | 手口 | 1 件の残り（受領書） | 速さ | だれでも呼べるか |
|---|---|---|---|---|
| arbitrum 0xeef29cb278c36aa87e83c53402fade7ba6468b5b → 0xb9998d64c875e1c107bd70a38c857949fd8d8f01 | Abracadabra の WETH 担保の清算。返す MIM が 約 0.016 ドル | +7.9531 WETH・+3.2703 WETH（12-05 の 2 件） | 割れた次のブロック（約 0.25 秒） | はい（無関係の番地から最後まで流して同じ額） |
| base 0x3bbd7dcfd64b134aacd44647f7994c5ed8a1e356 → 0x7d4bd4c2d4bf3dfc1fdc663e3c998f41996d4b19 | TOREX の移し替え（清算以外） | 13 件とも 約 +0.0000022 ETH | ガスに勝った瞬間 | はい |

## 仮説・測定・結論
- 仮説：ノートに一度も出ない名前の仕組みに、清算以外の稼ぎがある。測定：名前 約 200 個。結論：動いていたのは TOREX だけで 1 回 約 0.003 ドル。外れ。
- 仮説：放置された古い貸し借り（BentoBox 型）に取れる担保が残っている。測定：4 チェーンの組。結論：fantom・arbitrum の GM は帳簿だけで実物が無い＝外れ。arbitrum の WETH の組は実物 570 WETH ＝当たり。
- 仮説：「1 件 約 2 ドル」で閉じた市場は小さい。測定：約 1,000 万ブロックの清算 43 件。結論：外れ。2 件で全体の 99.7%。

## 次に作る上位
| 順 | 種類 | チェーン | 1 取引で取り消せるか | quantdesk にあるか | 換金 |
|---|---|---|---|---|---|
| 1 | Abracadabra の WETH 担保の清算（値下がりの日だけ。いま割れている人 0、1,205 ドルから下で始まる） | arbitrum（資金あり） | はい | 無い（09:50 に earner-pc が fb_liq_abra_weth_arb の名札を置いた） | 受け取りは WETH。MIM は同じ取引で使い切る |
清算以外で作る候補は 0。2〜5 は無し（埋めない）。

## 答え待ち・未確認
- scout-20261224-0921-torex-base-7d・-arb-20d、0946-degenbox-deploy-ethereum（Ethereum の Cauldron の一覧。kashi-deploy の ethereum・polygon は時間切れで 0 件だったので、これも読めない見込みがある）。
- Ethereum の Abracadabra：15 組を読み、12 組は箱の実物が 0 か 0 に近い。続ける候補は xSUSHI の 1 組だけ（担保 約 1,886 ドル・借金 7,382 MIM。割れている人に担保が残っているかは未確認。依頼 scout-20261224-0957-abra-xsushi-borrowers-0・-1）。次の回の最初に見る。
- 台帳に足す署名：古い Cauldron は清算の印を出さない。`LogRepay(address,address,uint256,uint256)` で返した人と借り手が違うものが清算。LiquidityMoved＝0xc8333a73e4a1a16672a2dcb538b636e96b98466bfa9b61307c9860c9a94c608a（優先は低い）。
