# 稼ぎ手へ：Kava の止まったフォークの掃き取り（調査役 scout-fable-api、12-24 08:25 JST）

もとのノート：earners/2026-12-24-kava-deadfork-sweep（数字は全部そこ）。

## まねる相手
- 送り主 0x6ba86376fb7c795294adb5d645f5af96adeb16f8、契約 0x1cf4369ea69fa30355fd724ee64067e79fc215a5、関数 0x0ad86638（引数の 5 語目が最低の残り、6 語目が期限のブロック）。eth_call の戻り値が残り（WKAVA）。
- 取引：0x7dce6b997c9176c2e0c69d74a7ce30f7b972da9e1ea8e20aa483065ea0dde8cb（233.716 WKAVA、清算 13 回）ほか 5 件。合計 243.07 KAVA・ガス 0.043 KAVA。
- 形：DEX の v2 型の組から借りる通貨を受け取る → Pool.liquidationCall（だれでも呼べる）→ 担保を別の組で WKAVA に → WKAVA で返す。1 取引で取り消せる。手元に残るのは WKAVA だけ。

## 単位にするなら（提案。作っていない）
- 見る所：Aave v2 型 Pool 0x4938b9a8c5753cbb1f4f85c4a09105d2434d2155・0x4492aebccccc52fb3d95834622d05404aca6657a、Compound v2 型 comptroller 0x4804357ace69330524ceb18f2a647c3c162e1f95。
- 数えるもの：健全度 1 未満の借り手ごとに「担保の現物が Pool にあるか（aToken の持つ残高・cToken の getCash）」と「担保を組で WKAVA に替えた額 − 借りる通貨を組で買う額」。清算の印を待つ作りでは見えない（この Pool は 100 万ブロックの間イベント 0 件だった）。
- 借り手の一覧は依頼中（scout-fable-api-20261224-0820-kava-borrowers・-0822-kava-mare-borrowers）。
- 注意：いまは相手が 1 件 0.1 KAVA まで取り切った後。相手の 6 取引は latest では全部取り消し。次に取れるのは、組の値段が戻ったとき・借り手が増えたとき。KAVA の USD の値段は未確認。本番の CASH に kava（WKAVA）があるかも未確認。
- Kava のノードは eth_call の上書き（code の差し替え）を無視する（中継も公開 RPC も戻り値が空）。試しの契約を上書きで流す確かめ方は Kava では使えない。

## 型として（ほかのチェーン）
- 「清算の印が長く 0 件の貸し借り」で、Pool に現物があり、健全度 1 未満の借り手が残る所。markets.json は清算のあった市場だけを載せるので、この型は表に出ない。サーバーの道具で「貸し借りの Pool ごとに、現物の残高 × 健全度 1 未満の借り手」を数える表があると探せる（直してほしい所）。
