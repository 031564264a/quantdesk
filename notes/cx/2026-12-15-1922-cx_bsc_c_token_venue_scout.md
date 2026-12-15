# cx_bsc_c_token_venue_scout（Codex 作り手、2026-12-15 19:22 JST）

## なぜ
検証済みのBSC稼ぎ手が扱う0xc1712b69系トークンに絞り、異なるDEX間の一時的な価格差と小口の往復取引を調べる。確定済み取引の資産収支から実際の稼ぎ手を探し、当方で再現できない利益は成績に加えない。

## まねる相手（根拠）
notes/earners/bsc-0x306cd1b6.md、稼ぎ手 0x306cd1b67f53b3ec51dabe461c1b7c219a951a3c、呼び出し先 0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc、観測関数 selector 0x27772d13・0xa5fdd7f6・0xc3c16ee4。u_earner_follow verdict=plausible、priced_txs=20、positive_share=0.4、edge=unproven。対象トークンは同データのtop_tokensから選択。DEX間の価格差を調べる手順はnotes/sources/nomipoyo.mdのcross-venue-split型。元の稼ぎ手がこのDEX間経路を使ったことは未確認。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"mode": "confirmed_receipt_scout", "token": "0xc1712b695b8db171207735beea4f9896f03a7777", "venues": [], "observed_earners": [], "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "sim_status": "no_executable_route", "candidate_venues": 1, "status": "insufficient_distinct_dexes", "rpc_calls": 0, "error_samples": []}}

```

# BSC小口DEX間価格差の稼ぎ手探索

## 仮説

`bsc-0x306cd1b6.md` の稼ぎ手が扱った `0xc1712b695b8db171207735beea4f9896f03a7777` とWBNBの組み合わせで、異なるDEXの価格差が一時的に2%以上になると、300ドル以下の往復取引でもガス後の利益が残る場合がある。

元の稼ぎ手はplausibleだが、価格付き20件のプラス割合は40%、中央値は−0.1168ドル。DEX間往復の成功例は未確認。探索手順には `notes/sources/nomipoyo.md` の試験中の型を使う。

## 測定方法

- 900秒ごとにDexScreenerから対象ペアを取得。流動性1,000ドル以上で異なるDEXを最大3か所選ぶ。
- 5ブロック前の同一ブロックでtoken0、token1、getReservesをeth_callし、最大価格差と連続観測時間を記録する。5ブロックは再編への余裕であり、確定性の保証はない。
- 価格差2%以上のとき直近最大64ブロックを調べ、同一取引内で異なる2プールを往復した1〜300ドルの取引を抽出する。
- receiptで送信者のWBNB支出・受取、中間トークンの純増減ゼロ、実測ガスを照合する。他資産の送受信、mint、burn、片側だけの受取は除外する。
- 当該取引のアドレス、関数、ブロック、順番をlatestに残す。内部ネイティブ移動は未検証のため、観測利益は候補としてのみ扱う。
- チェーン内の経路なのでブリッジは不要。移転制限と当方の実行時間は未確認。観測時点より前の成立取引から勝敗を推定せず、raceはunknownにする。

## 前後で比べる指標

| 指標 | 導入前 | 導入後24時間 |
|---|---:|---:|
| この単位の観測回数 | 0 | 未測定 |
| 同一ブロックで比較できたDEX数 | 未測定 | 未測定 |
| 2%以上の価格差の観測回数 | 0 | 未測定 |
| 価格差の連続観測時間 | 未測定 | 未測定 |
| 小口往復の検出件数 | 0 | 未測定 |
| receipt照合済みプラス候補数 | 0 | 未測定 |
| 当方のsim_ok件数 | 0 | 未測定 |
| 当方のガス後推定純益 | 0ドル | 未測定 |
| RPC回数・errors | 0・0 | 未測定 |

## 取れない条件と限界

異なるDEXの対象プールが2つ未満なら探索を終了する。既存のBSC薄いプールの逆方向Swap探索とは区別し、同一取引内の異なるDEX間往復だけを対象とする。既存単位の内部の対象アドレス一覧は提示されておらず、対象プールの重複は未確認。

今回は稼ぎ手探索専用。自分のアドレスで実行可能な往復関数と引数が確認できていないため、取引のeth_callは行わず、sim_ok=false、sim_net_usd=null、calldata=null、opportunities=0とする。本人の取引再生による利益の誤計上を避ける。1Aの実証には使えない。

## 結論

未実行・未測定。提示材料だけで作成したため、対象ペアの存在、RPC応答、実行時間は未検証。24時間で対象ペアまたは有効な往復候補が0件なら、その理由を取れなかった記録に残す。
