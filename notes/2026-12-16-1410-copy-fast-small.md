# 12-16 14:10 小さな利益でもすぐまねる（オーナー指示）

> 「エッジは何度も現れない。利益が取れる方法があればすぐに真似をする。長い期間で大きな利益を狙うと間口が狭くなる。どんなに小さな利益でもコツコツ積み上げる」

## 見つかった詰まり（前の値）
1. 稼ぎ手のノートを書く処理が LLM の作り手（agents_ds/builder.py）の中にあり、作り手が止まって 12-16 01:07 から約 13 時間、新しいノート 0。
2. 全取引の流し見（u_scout_tx_earners）が 0.5 ドル未満の利益を捨てていた。2 回以上のものだけ稼ぎ手にしていた。1 単位 10 件まで（ノート書きの側）。
3. 稼ぎ手が見つかっても「まねる型」が無く、カードは needs_template のまま誰も作らない。
（本番 bot の最低利益はすでに 0.01 ドル：12-15 19:34 のオーナー指示）

## 直したこと
- tools/harvest_earners.py：ノート書きを LLM から切り離し、qd-sync が 15 分ごとに実行。各 scout の earners をすべて（1 回 400 件まで）。
- u_scout_tx_earners：MIN_PROFIT_USD 0.5 → 0.0001（ガス代を引いてプラスならすべて）、1 回でも稼ぎ手にする、earners を 30 → 200 件。
- u_earner_verify（14:05）：1 件でもプラスなら plausible、全部を 2 分ごとに確かめ直す。
- 新しい単位 u_copy_replay：plausible の稼ぎ手の取引を、その 1 ブロック前に自分の契約（CopyProbe、state override で置くだけ）から
  同じ呼び出しで出したら、ガス代を引いてプラスかを試す。copy_ok / copy_no_profit / copy_revert（相手専用の契約か元手が要る）/ orig_fail / no_archive。
- 型 copy_call（pending）：copy_ok を本番にする型。同じ呼び出しを自分の契約から出し、残高が増えなければ取り消す（atomic_revert）。
  本番用の契約 CopyExecutor はまだ無い。copy_ok が出たら作る（オーナーのデプロイが要る）。
- wiki_digest：copy_ok は最優先のカード。

## 測るもの（後の値）
- notes/earners の増え方（1 日の新規）、u_earner_verify の plausible の数、u_copy_replay の tally（とくに copy_ok の数と合計）。
## 気をつけること
- 割り込みはしない：見るのは確定した過去の取引だけ。本番の copy_call も、公開の待ち行列の取引を写して先に出すことはしない。
- 脆弱性の悪用に見える稼ぎ（1 回で大きすぎる・知らない契約から抜いている）はまねない。copy_ok でも本番の前に中身を見る。
