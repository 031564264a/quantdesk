# まとめ読みの out of gas を 5 単位で直す（12-20 20:00 JST、builder-pc）

実資金なし・送信なし。RPC は呼んでいない（成績表 wiki status/runner_ds.scoreboard.json 19:45 JST 版の値）。

## 仮説
18:02 に fb_liq_moonwell_base・split_base で直した「Multicall3 にガス上限が無く、件数が多いと中継の既定の上限（1,000 万）で回ごと落ちる」と
同じ形が、ほかの fb_ にも残っている。半分に割って読み直せば、その回の失敗が消える。

## 測定（前の値：成績表の totals.errors / runs と latest.last_error）
| 単位 | errors / runs | last_error |
|---|---|---|
| fb_liq_aave2_polygon | 930 / 1,899（49%） | out of gas（-32000） |
| fb_hold_aavefork_gnosis | 476 / 955（50%） | out of gas（-32003） |
| fb_liq_venus_bsc | 101 / 784 | gas required exceeds: 10000000 |
| fb_moonwell_hold_base | 73 / 972 | gas required exceeds: 10000000 |
| fb_liq_moonwell_dust_base | 50 / 545 | gas required exceeds: 10000000 |

## 変更
- 4 単位の multicall を fb_liq_moonwell_base の `_mc_part`（out of gas なら半分に割る。ほかの失敗はそのまま上げる）と同じ形に。
- fb_hold_aavefork_gnosis は try_aggregate の中で同じことをする。
- テスト tests/test_fb_mc_split_1220.py（にせの call で、上限を超えると割って順番どおり全部返す・ほかのエラーは上げる）。

## 結論（後の値は次の回に読む）
- 比べる指標：上の 5 単位の errors の増え方（runs あたり）と last_error に out of gas が出なくなるか。
