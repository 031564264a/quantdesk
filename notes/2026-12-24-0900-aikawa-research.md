# 偵察役のまとめ 2026-12-24 08:46〜09:02 JST（scout-fable-api）

## 仕分けた件数
流し見の続き 7,735 件（2,760 組・34 チェーン、深掘り候補 3 組）、research の取引 397 件（新しい 103 件は依頼に出した）、event_ledger の top 600 行・flash_borrowers 400 行の番地の突き合わせ。合計 約 9,100 件（ledger/batch-20261224-0847-scout-fable-api）。

## research の単位（0.5）
132 本を見た（結果に取引なし 77 本）。新しい取引 103 件を 11 チェーンの依頼にまとめた（scout-fable-api-20261224-0858-research-*）。受領書でプラスと確かめた相手はこの回 0（答え待ち）。

## DefiLlama 調査（3b）
index.json：chains_done_this_round 431／376、tvl_share_done 1.0、protocol_rows 18,051、protocols_with_candidates 171。候補があって番地も名前もノートに無い行は 0（tools/scout_batch_llama_unseen.py --with-candidates）。この回に新しく判定した行は 0。

## 深掘りした相手
- pls 0x7f2dd8073cacaeec59b42ec62141ba6cb5541db2（契約 0x3e9c37db）：PulseChain に写った unFederal と Fuse の Badger の組の清算 10 回を 1 取引（0x0b361ad1…）で。WPLS +1,295,965・ガス 2,873 PLS ＝ 約 +6.57 ドル。元手なし（PulseX の組から借りる）・だれでも呼べる・借り手は 11.5 日以上前から同じ不足額で残っていた。earners/2026-12-24-pls-forkcopy-sweep。
- 同じ手口：pls 0x953c1ba7（0x5a69e2a7…、写しの Aave v3 で 20 回、橋の USDC +3.995）、0x88e2e7ae（0xccdac433…、ほぼ 0）。
- 流し見の候補 3 組（base 0x5bd27fdc・bsc 0x96968c3a・zksync 0x08b00cee）は手持ちの売り買いと ETH の包み。まねない。

## 仮説・測定・結論
- 仮説：台帳の番地の無い行は、だれも見ていない相手。測定：3 行とも pls の同じ 1 取引。結論：当たり（1 件）。
- 仮説：速さ勝負。測定：不足額が 10 万ブロック前から同じ・取引の順番 301 番目。結論：外れ（放置）。
- 仮説：大きい。測定：見えた 1 週間で 3 人・合計 約 10.6 ドル。結論：外れ（小さい）。

## 次に作る上位
| 順 | 種類 | チェーン | 1 取引で取り消せるか | quantdesk にあるか | 換金 |
|---|---|---|---|---|---|
| 1 | 写しの貸し借り（Compound 型・Aave 型）の放置された借り手を、PulseX の組から借りて清算（まず数えるだけ） | pls | はい | 無い（pls は fb_keeper_liquidloans_pls だけ） | 受け取りは WPLS。相手は売って橋で外に出している（中身は未確認）。PLS は CASH に無いので paper だけ |
2〜5 は無し（埋めない）。

## 答え待ち・未確認
- scout-fable-api-20261224-0858-research-*（11 チェーン・103 件）、-0847-base・-bsc・-zksync（この回に rpc_quick で読んだので、答えは確かめ直しに使うだけ）。
- pls：2 つの Comptroller のほかの借り手・ほかの写し（Compound v2 本体・Cream・Fuse のほかの組・Aave v2）の残り。借り手の名簿は 2023 年 5 月より前の Ethereum の Borrow の印から 1 回作れば足りる。
- 台帳に足す署名：なし（Compound 型の LiquidateBorrow・Aave の LiquidationCall は既にある）。
