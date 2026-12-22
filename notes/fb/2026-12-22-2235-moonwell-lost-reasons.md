# fb_liq_moonwell_split_base・fb_liq_moonwell_base：先に取られた清算の理由を記録する（2026-12-22 22:35、builder-pc）

## 仮説
split は lost 28、base は lost 95（いずれも 22:15 の成績表）。読み方の遅れが原因ではないことは分かった（2026-12-22-2225-moonwell-accrue-not-needed.md）が、理由の内訳が無い。
「最後に見たときの判定」を清算ごとに残せば、どれを直せば取れるかが数で分かる。

## 変えたもの（記録だけ）
- 成績に `lost_reasons`（理由ごとの累計）・`lost_examples`（直近 10 件：取引・ブロック・借り手・市場・返済の量（借入の通貨の最小単位）・理由・判定したブロック・最後に不足を読んだブロック・飛ばし中か）・`note_error`（記録の失敗）を足した。
- 理由の名前：

| 名前 | 意味 |
|---|---|
| no_shortfall | 最後に見たとき不足 0 |
| dust / cash_short | 塵で飛ばした / 担保の市場の現金が足りず小さくなった |
| sim_fail:<名前> / sim_negative | 試算の取り消し（いちばん多い名前）/ ガス後マイナス |
| sim_positive:… | 試算はプラスだった（split は intent か held_<出さなかった理由>） |
| no_pair（base）/ no_split_coll・split_coll_not_takeable・left_to_base・no_split_cash（split） | 組が作れない / 分配口の担保が無い・取れない・base の持ち場・増える現金が無い |
| waiting | 順番が回らなかった・時間切れ |
| positions:… / simulate:… / eth_price | 読み取りの失敗 |
| skip_unrecorded / not_recorded_yet / log_late | 記録を始める前から飛ばしていた / まだ記録が無い / 清算のログを読むのが遅く、清算の前の姿が残っていない |
| unknown_borrower | 知らない借り手（race の unknown。数だけで例には入れない） |

- 数えるのは入れた後の分だけ。unknown_borrower を除いた合計が、入れた後の lost_race の増え方と合う。
- 状態の上限：判定 600 人（不足のある借り手だけ）・理由 40 種・例 10 件。

## 測定（変える前と後）
- 偽のチェーンで base を 4 回ずつ動かして比べた（プラス・ガス後マイナス・試算の失敗の 3 通り）：RPC の並びは 162・57・72 回で前後まったく同じ。成績（依頼を含む。新しい欄と時間は除く）・飛ばす相手も同じ。
- split は、記録の関数を外したときと依頼・試算の数・飛ばす相手が同じことをテストで確かめた。
- 足した時間：不足 500 人で 1 回 約 0.08 ms、状態の保存が 約 0.5 ms（35 KB）増える（この PC）。サーバーでの 1 回の時間（base 4.18 秒・split 1.12 秒）は反映後に見る。

## 次の回の最初に見るもの
- lost_reasons の内訳と note_error が空か、sec が前と同じか。
- cash_short が多ければ市場の現金の話、no_shortfall が多ければ見る間隔（split は不足の読み直しが 10 分ごと）、dust なら足切りの額を見直す。
- 入れてから 6 時間ほどは skip_unrecorded が混ざる。
