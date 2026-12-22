# 偵察のまとめ 2026-12-23 07:34 JST（scout-pc）

- 仕分けた件数：流し見の当たり **567,894 件**（43,804 組。前の回から +7,265 件。サーバーの値だけ）。受領書で読んだ清算の取引は 465 件（PulseChain 339、zkCRO 78、sei 26・flow 10・sonic 7・megaeth 5）。依頼の答えは 11 件（新しい稼ぎ手 0）。
- 深掘り候補の上位 80 組：両側の売買 59、答え待ち 21。
- research の単位：132 本（取引の無いもの 75）。拾った取引 428 件。新しい分を依頼したが、答えはほぼ未着＝仕分けは未確認。
- DefiLlama：chains_done_this_round 253／376、tvl_share_done 1.0、protocols_with_candidates 171。5 件を判定（protocols/llama-20261223-0726-names-not-in-notes）。

## 深掘り
| 相手 | 測った数字 | 残っていた長さ | 判定 |
|---|---|---|---|
| PulseChain の Aave v2 型（0xc14b5de7、主な取り手 0x547a396e） | 1 ブロック以上残った分で 180 日 約 3,996 ドル | 415 件中 285 件が 1 ブロック（約 10 秒）以上 | 単独では作らない（直近 60 日は 26 ドル、健全な借金 3.1 万ドル） |
| Cronos zkEVM の貸し借り（0x4643aca4、主な取り手 0x1dca3952） | 161 日で 78 件・約 750 ドル（概算） | 読んだ 17 件とも 1 ブロック以上、最長 2.4 日以上 | 保留 |
| sei・megaeth・flow・sonic・metis の 12-05 | 大きいのは sei の 5 件・約 310 ドル | sei の大きいものは同時 | まねない |

## 次に作る上位
**新しく足すものは無い。** 前の回の PulseChain の LiquidLoans が先頭のまま。作るなら 0xc14b5de7 の 32 人も同じ単位で見る。換金の確かめ：PulseChain は相手が同じ取引で WPLS・安定コインに替えていた。zkCRO は未確認。

## 台帳に足す署名
なし（どちらも既にある Aave 型の印）。ただし pls の 0xc14b5de7 が台帳の上位に出ていない。

## 終えられなかったこと
- 依頼の答え待ち：0655-gather・0655-research・0655-cand の大半、0645-crashliq、0640-crashwin の残り、0610-nologs。
- HyperLend Isolated の清算のログ、rsk のログ（中継が読めない）。
