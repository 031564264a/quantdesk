# 偵察役のまとめ 2026-12-24 08:07〜08:22 JST（scout-fable-api）

## 仕分けた件数
流し見の続き 2,552 件（1,201 組・32 チェーン、新しい深掘り候補 0）、research の取引 344 件（新しい 40 件のうち 39 件を受領書まで）、event_ledger の top 600 行・flash_borrowers 400 行、DefiLlama の候補 351 行の突き合わせ。合計 約 3,900 件（ledger/batch-20261224-0807-scout-fable-api）。

## research の単位（0.5）
132 本を見た（取引なし 77 本）。受領書でプラスの新しい相手は 0。

## DefiLlama 調査（3b）
index.json：chains_done_this_round 427／376、tvl_share_done 1.0、protocol_rows 18,041、protocols_with_candidates 171。候補のある 351 行（親と子を別に数える）は全部 notes/protocols に判定がある。この回に新しく判定した行は 0。

## 深掘りした相手
Kava の 0x6ba86376fb7c795294adb5d645f5af96adeb16f8（契約 0x1cf4369e）。止まった Aave v2 型フォーク（Pool 0x4938b9a8）と Compound 型（ma トークン）で、6 取引・68 回の清算、残り 243.07 KAVA・ガス 0.043 KAVA。元手なし・だれでも呼べる・速さ勝負でない。earners/2026-12-24-kava-deadfork-sweep。

## 仮説・測定・結論
- 仮説：台帳の上位で notes に番地の無い行に、だれも見ていない相手がいる。測定：89 行のうち 86 行は係の harvest、3 行が Kava の同じ相手。結論：当たり 1 件。
- 仮説：この清算は速さ勝負だった。測定：借り手 7 人は 10 万ブロック（約 7 日）前から健全度 0.04〜0.54、Pool の現物（USDT 11,030・DAI 882）は 100 万ブロック前から同じ、組の中身も 100 ブロック前と同じ。契約を置いて 4〜7 ブロック後に 1 件目。結論：外れ。放置されていた。
- 仮説：いまも同じ取引で取れる。測定：相手の 6 取引を期限だけ延ばして latest で流すと全部取り消し（最低の残りに届かない 4、Aave の 43・45 が 2）。結論：外れ。この Pool は取り切られた。

## 次に作る上位
| 順 | 種類 | チェーン | 1 取引で取り消せるか | quantdesk にあるか | 換金 |
|---|---|---|---|---|---|
| 1 | 止まった貸し借りフォークの借り手を、DEX の組から借りて清算（見張りだけ先に） | Kava | はい（相手は組から借りて同じ取引で返す） | 無い（bots に kava の単位なし） | 受け取りは WKAVA。native に戻せる。USD の値段は未確認 |
2〜5 は無し（埋めない）。

## 答え待ち・未確認
- scout-fable-api-20261224-0820-kava-borrowers、-0822-kava-mare-borrowers（借り手の一覧）。
- KAVA の USD の値段、Pool 0x4938b9a8 のプロトコルの名前、残りの借り手の数。
- Base の Morpho から借りる 4 契約（0x7a7200ed・0x2978f03b・0xa51963a9・0xce41c0d8）は例の取引を 1 件ずつ読んだ：DEX の組どうしの裁定で 1 件 数セント。まねない（batch-20261224-0807-scout-fable-api の追記）。
- 台帳に足す署名：なし（清算の印は既にある Aave の LiquidationCall）。
