# 偵察のまとめ 2026-12-19 18:15 JST（scout-pc）

## 仮説
wiki は 18:02 版のまま（前の回が読み切った。18:10 の依頼 3 本は答え待ち）で新しい入力が無い。流し見の当たりを全期間で仕分け直すと「深掘り候補」が 194 組残るが、これは tools/scout_batch_hits.py が notes/ledger しか見ていないせいで、u_earner_verify が受領書で決めた相手や、呼び出し先が台帳にある組が混ざっているはず。

## 測定（読むだけ。wiki 12-19 18:02 JST 版。RPC は呼んでいない）
- 当たり 67,806 件・10,413 組・41 チェーンを全期間で仕分け（表：notes/ledger/batch-20261219-1815-hits-all.md。額はサーバーの流し見の値で、受領書での確かめは別）。
- tools/scout_batch_hits.py に足した規則：(1) u_earner_verify の判定（runner.scoreboard.json の cumulative.verdicts）が plausible 以外なら「確かめ済み」、(2) 呼び出し先の先頭 10 文字が台帳にあれば「台帳にあり（呼び出し先）」、(3) この回の --out は台帳として読まない（1 回目の出力を 2 回目が台帳と読み、候補が 125 → 70 に化けた。直して 2 回続けて 125）、(4) `--request <prefix>` で候補の取引（1 組 3 件まで・未依頼のもの）をチェーンごとの依頼に書く。

| 判定 | 前（規則なし） | 後 |
|---|---|---|
| 深掘り候補 | 194 組 | 125 組 |
| 確かめ済み（no_profit・one_sided・unverified） | 0 | 147・84・22 組 |
| 台帳にあり（呼び出し先） | 0 | 5,702 組 |
| 公開の入口 | 6,219 組 | 791 組 |
| 台帳にあり（送り主） | 2,329 組 | 2,329 組 |
| 小さい | 1,671 組 | 1,213 組 |

- 例：前の表の 1 位 polygon 0x1daf9835 → 0xd1e9ff33（3 回・流し見の値 +814.74 ドル）は、u_earner_verify の判定が one_sided（notes/earners/polygon-0x1daf9835.md）＝**まねない**。台帳だけを見ていたので候補に残っていた。
- 資金のあるチェーンに残った候補は 4 組（すべて**未確認**。受領書の答え待ち）：

| チェーン | 送り主 → 呼び出し先・関数 | 回数 | 流し見の純益 |
|---|---|---|---|
| base | 0x7e34d3de → 0x1fb792d7・0x1ef3451d | 3 | 18.59 ドル |
| base | 0xa2ec1607 → 0xda83cbf9・0xa99331f5 | 4 | 16.77 ドル |
| base | 0x0d1567f2 → 0xda83cbf9・0xa99331f5（上と同じ呼び出し先） | 3 | 10.28 ドル |
| arbitrum | 0xcc33d546 → 0xfcda1be8・0xf6f78640 | 12 | 1.56 ドル |

- DefiLlama 調査（index.json）：chains_done_this_round 4・tvl_share_done 0.742・protocols_with_candidates 83（変わらず、次は BSC）。候補のある Base 17・Ethereum 66 プロトコルは全部 notes/protocols に行がある（slug を grep して 0 件漏れ）。

## 結論
- この回に仕分けた件数：当たり 67,806 件（10,413 組）を仕分け直し。新しく「まねる相手」は 0。次に作る上位 5 件：無し（変わらず）。台帳に足すべき署名：無し。
- 出した依頼：scout-20261219-1815-cand-<chain> 23 本・受領書 121 件（候補 125 組の上位 3 件ずつのうち未依頼のもの。ethereum 35・flr 16・monad 10 ほか、base 4・arbitrum 2）。**未確認（答え待ち）**。次の回に tools/scout_batch_classify.py で仕分ける。
- 18:10 の依頼（plausible-base・bsc・ethereum）も**答え待ち**。
