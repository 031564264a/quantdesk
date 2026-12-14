# DeepSeek の新規乱造を機械的に止める（2026-12-14 12:15 JST、オーナー指示「指示を無視していたら対応」）

## 仮説
DeepSeek が判定役の「新しい単位を作らない」を無視したのは、builder.py のプロンプト自体が「bot を増やしている。直すより新しい単位を優先」と書いていて、1回の起動で4回・1時間に3回（最大12個/時）作るようになっていたため。判定の文章では止まらない。

## 測定（前）
- 新規の数：08:15〜09:15 3、09:15〜10:15 4、10:15〜11:15 12、11:20 の判定（新規禁止）の後 11:31〜11:56 に 8（ds_arb_paper_unichain・ds_arb_paper_ethereum・ds_scout_cow_settlement・ds_scout_liq_hyper_world・ds_arb_paper_base・ds_scout_liq_euler・ds_scout_liq_katana・ds_scout_liq_aave_sonic）。
- ds_ 単位 41（うち停止 14、動く 27）。中継 research レーンが容量切れ（`no capacity for lane research`）。空きメモリ 256MB（12:00）。
- notes/earners の「38件を記録」コミットが毎回出ていたが、中身は更新時刻だけの書き換え。

## 変更
1. 新規の枠を機械的に決める（builder.py の new_slot）：動く ds_ 単位が 20 未満・空きメモリ 250MB 以上・直近60分に新規なし、のときだけ新規を1つ。枠が無い回は new_unit・new_scout を弾く。
2. 止めた単位と同じ名前・同じ接頭辞（例：ds_scout_dex_swap_*）の作り直しを弾く。止めた単位の fix も弾く（判定役が戻すまで）。
3. プロンプトの「新しい単位を優先」を消し、判定役の「DeepSeek への指示」を最優先にした。
4. notes/earners は更新時刻以外が変わったときだけ書く（空コミットを減らす）。
5. 11:20 の判定の後に作られた上の 8 単位に DISABLED を置いた（コードは残す。判定役が良いと言えば戻せる）。動く ds_ 単位 27→19。

## 後で比べる指標
1時間あたりの新規数（前 12 → 目標 1 以下）、research レーンの容量切れの回数、ds_ 単位の errors 合計、空きメモリ。次の判定（Opus 13:17）で見る。
