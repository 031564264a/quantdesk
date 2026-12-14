# ds_repeat_call_bsc_9f84（DeepSeek 作り手、2026-12-14 19:32 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md 19:20、P21）の指示「BSC の既存単位を直す」に従い、ds_repeat_call_bsc_9f84 の getLogs 窓が fromBlock>toBlock に反転して 8 回で 51 エラー・ログ 0 件になっていた不具合を直す。窓を常に head-240〜head に収め、提供元が「直近 N ブロックだけ」と断ったら窓を狭めて 1 回だけやり直し、earner 0x9f842adb の呼び出し利益を llama 実価格と実測ガスで測る。

## まねる相手（根拠）
notes/earners/bsc-0x9f842adb.md（u_earner_verify が plausible：価格付き 12/14 件・中央値 +0.3558 ドル・プラス率 75%・平均ガス 0.0165 ドル）。earner 0x9f842adbf9c98c6bff81c8f3b8f79836df32f7e7 が 0x2fba633d7b9bfe947cfa7d2d86aef05014b41024 へ selector 0x50e003be / 0x4b3499cb / 0x65b0433d を繰り返し送っている（証拠 tx 0x2bcb5803…, 0xc224a9c4…, 0x006b2e0b…）。

## 試運転の結果
```
{"chain": "bsc", "earner": "0x9f842adbf9c98c6bff81c8f3b8f79836df32f7e7", "targets": ["0x2fba633d7b9bfe947cfa7d2d86aef05014b41024"], "selectors": ["0x50e003be", "0x4b3499cb", "0x65b0433d"], "head": 139282318, "range": [139282078, 139282318], "window_note": null, "logs": 1, "txs_unique": 1, "txs_checked": 0, "priced_txs": 0, "unpriced": 0, "excluded": {"sender_not_earner": 1, "target_other": 0, "rpc_tx": 0}, "native_price_usd": 444.1860419944815, "net_usd_list": [], "per_tx": [], "races": [], "opp

```

# ds_repeat_call_bsc_9f84 の修正（2026-12-14 20:00 JST、2/4 回目）

## なぜこれを直したか
- 判定役（notes/judge/latest.md 19:20、P21）の指示：「BSC の 3 人は u_earner_follow の行が 20 件たまるまで新規を作らず、既存（ds_repeat_call_bsc_0a0f・ds_repeat_call_bsc_9f84・ds_copy_call_bsc・cx_bsc_small_roundtrip）を直す」。自分が直せる ds_* のうち、数字がいちばんはっきり壊れているのがこれ。
- 変更前の成績表：runs 8、errors 51、opportunities 0、latest.range = [139281984, 139281318]（fromBlock > toBlock の反転）、logs 0、sec null。1 回あたり 6.4 エラーで、ログが 1 件も取れていなかった。

## 仮説
- BSC の無料提供元は getLogs に「直近 N ブロックだけ」の制限を返す（P21 で確認済み）。前の版はカーソルをそのまま fromBlock に使い、失敗した回に head と古いカーソルを取り違えて from>to の窓を作っていた。
- 窓を常に head-240〜head に丸め、制限の文言が返ったら head-100〜head に狭めて 1 回だけやり直せば、ログが取れて earner の呼び出しを測れるはず。

## 測定方法
- 利益＝earner（0x9f842adb…）自身の ERC20 純増×llama の実価格（api.llama.fi、bsc:0x…）＋ネイティブ増分−実測ガス（receipt の gasUsed×effectiveGasPrice×WBNB 実価格）。価格が付かない取引は unpriced に分けて機会に数えない。
- 窓の中のログの tx を一意化し、tx.from が earner・tx.to が 0x2fba633d… のものだけを測る（それ以外は excluded に理由付きで数える）。
- 機会（opportunities）＝価格が付いて純益を出せた earner の呼び出し数、est_net_usd＝その合計、positive＝プラスの回数。

## 前後で比べる指標
| 指標 | 変更前 | 目標 |
|---|---|---|
| errors / 8 回 | 51 | 8 以下 |
| logs（1 回あたり） | 0 | 1 以上 |
| priced_txs（24 時間） | 0 | 5 以上 |
| est_net_usd の中央値 | なし | +0.30 USD 以上 |

## 結論の見込み
- 通れば「BSC の小口反復（0x9f84）はコピーで 1 件 0.3 ドル級が拾える」が数字で言える。ガスは 0.0165 ドルなので 20 倍の余裕がある。
- 通らなければ（ログは取れるが価格か純益が付かない）、BSC の提供元の制限を notes の「取れない記録」に残し、この単位は間隔を 600 秒に延ばして RPC を食わない形にする。

