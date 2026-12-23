# 偵察役のまとめ 2026-12-24 07:15〜08:06 JST（scout-pc）

## 仕分けた件数
流し見 5,623 件・受領書の答え 176 件・research の取引 419 件。合計 約 6,200 件（ledger/batch-20261224-0806-scout-pc）。

## research の単位（0.5）
132 本を見た（結果に取引なし 77 本）。取引 419 件のうち新しい 29 件を依頼し、答えが届いた。新しい候補 0。

## DefiLlama 調査（3b）
index.json：chains_done_this_round 417／376（一覧だけのチェーンを含む）、tvl_share_done 1.0、protocol_rows 18,025、protocols_with_candidates 171。この回に判定した行は 4：MoneyOnChain（取り手あり）、RIF on Chain（保留）、Sigma Money（取れない）、Reflexer（取れない）。候補の無い理由（親と子を別に数える）：adapter_unreadable 8,605・no_logs 7,501・no_contract_on_chain 2,346。

## 深掘りした相手
Rootstock の Money on Chain（0xf773b590af754d597770937fa8ea7abdf2668370）で DOC を定価で作る・戻す裁定。清算以外・元手なし・だれでも呼べる。詳しくは earners/2026-12-24-rootstock-moc-doc-arb。

## 仮説・測定・結論
- 仮説：「番地が分からない」で止まった行に取れるものが残っている。測定：番地を symbol() と読み取り関数で確かめると、15 分で相手 5 契約と 12-05 の 3 ブロック続いた黒字（約 168〜243 ドル）が出た。結論：Revert Lend に続いて 2 件目の当たり。
- 仮説：値段の差の式だけで機会を数えられる。測定：12-05 05:49 JST から後は式で 2〜4% の黒字、試算では全部失敗（プールの USDT0 が空）。結論：外れ。試算が要る。

## 次に作る上位
| 順 | 種類 | チェーン | 1 取引で取り消せるか | quantdesk にあるか | 換金 |
|---|---|---|---|---|---|
| 1 | DOC の定価と DEX の差（清算以外） | Rootstock | はい（試しの契約で確かめた） | 無い。limits.yaml にもチェーンが無い | rBTC が残る |
2〜5 は無し（埋めない）。

## 答え待ち・未確認
- scout-20261224-0803-moc-gap-normal・-crash（1 ブロックずつの窓の数）、0725-gather-ethereum・bsc、0640・0650-revertlend-*（12 本中 2 本が届いた。読んでいない）。
- 台帳に足す署名：なし（Money on Chain の受領書の印は頭 8 桁 0x6acb83bb まで。全体と名前は未確認）。
