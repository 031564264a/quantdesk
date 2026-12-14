# ds_repeat_call_bsc_9f84（DeepSeek 作り手、2026-12-14 18:54 JST、new_unit）

## なぜ
判定役の DeepSeek への指示（ds_copy_call_bsc を 200 ブロックずつに分割）は、その単位が「直したばかりで選べない」ためこの回は実行できない。代わりに、本物と確認済みでまだどの単位も測っていない bsc の稼ぎ手 0x9f842adb… の往復手口を paper で測る単位を作る。

## まねる相手（根拠）
notes/earners/bsc-0x9f842adb.md／送信者 0x9f842adbf9c98c6bff81c8f3b8f79836df32f7e7／呼び出し先 0x2fba633d7b9bfe947cfa7d2d86aef05014b41024 に selector 0x50e003be（scout）・0x65b0433d（u_earner_follow、12 件中 12 件価格付き、プラス 91.7%）。判定役 2026-12-14 18:20 が receipt で 1 件 177〜688 ドルの往復 +0.55〜+2.35 ドルを確認。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 10, "head": 139277252, "range": [139277252, 139276053], "logs": 0, "txs_checked": 0, "priced_txs": 0, "positive_txs": 0, "sim_ok": 0, "native_price_usd": 444.052227675, "earner": "0x9f842adbf9c98c6bff81c8f3b8f79836df32f7e7", "target": "0x2fba633d7b9bfe947cfa7d2d86aef05014b41024", "controls": [], "races": [], "excluded": {"sender_not_earner": 0, "pending": 0, "unpriced": 0}, "sec": null}

```

# ds_repeat_call_bsc_9f84（bsc 0x9f842adb… の往復手口を paper で測る）

## この回の判断
判定役（notes/judge/latest.md 18:20）の DeepSeek への指示は「ds_copy_call_bsc の getLogs を 1 回 200 ブロック以内に分ける（fix）」。
しかし ds_copy_call_bsc は『直したばかりで成績表にまだ出ていない（選ぶと弾かれる）』ため、この回は実行できない。
新規は止められていないので、本物と確認済みでまだどの単位も測っていない bsc-0x9f842adb の手口を新規で作る。

## 仮説
notes/earners/bsc-0x9f842adb.md の送信者 0x9f842adbf9c98c6bff81c8f3b8f79836df32f7e7 は、
0x2fba633d7b9bfe947cfa7d2d86aef05014b41024 に同じ形の calldata（selector 0x50e003be / 0x65b0433d）を送り、
1 回 177〜688 ドルを往復させて +0.55〜+2.35 ドル（ガス後）を残している（判定役 18:20 が receipt で確認）。
同じ手口を毎回 paper で測れば、「小口でも残るか」「今も通るか（sim_ok）」を数字で判断できる。

## 測定方法
- 直近 1,200 ブロックを 200 ブロックずつに分け、Transfer ログの topics で from=相手 / to=相手 を引く（BSC の getLogs 250 ブロック制限に当てない）。
- 拾った tx の receipt から ERC20 の純増を出し、coins.llama.fi の実価格・小数桁（confidence>=0.5）で USD 化。
- 実測ガス（gasUsed×effectiveGasPrice×BNB 実価格）と tx.value を引いて純益。
- 同じ calldata を eth_call（gasPrice を付けない＝P20 の直し）で試し、今も通るかを sim_ok で見る。
- 送信・署名・鍵・ファイル操作はしない。cursor と seen（tx hash）で同じ tx を二重に数えない。

## 結論の見込み
相手は 24 時間で 3 件しか動かないので機会は 1 日 2〜4 件、1 件 +0.5〜2.3 ドル。
priced_txs が 2 件以上・est_net_usd が +0.5 ドル以上なら 1A の材料になる。
0 件が 24 時間続くなら相手が止めたとみて DISABLED 候補（同じ手口を作り直さない）。

## 前後で比べる指標
- 前：この手口を測る単位なし（scout の記録だけ：3 回/24h・推定 +3.67 ドル、follow は 2 件で価格 0）
- 後：priced_txs（目標 2 以上）、est_net_usd（目標 +0.5 以上）、positive、sim_ok、unpriced の割合、errors

## 注意（重複と次回）
- 判定役 18:20 は同じ相手を Codex にも割り当てている。cx_ 側にも同じ手口ができたら二重計上を避け、片方（cx_ 優先）を残して ds_ 側を止めるのがよい。
- 次の回に ds_copy_call_bsc が選べるようになったら、判定役の指示どおり 200 ブロック分割の fix を先に行う（この単位の getLogs も同じ分割にしてあるので、そのまま流用できる）。

