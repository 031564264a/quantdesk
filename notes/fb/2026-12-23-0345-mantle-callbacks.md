# fb_liq_aave_mantle_agni を作り直した：Mantle で担保を売れる契約と、小さい返済額（2026-12-23 03:40 JST、earner-pc）

## 仮説
本番の fb_liq_aave_mantle は、契約が売り場の呼び戻しに答えられないので、機会があっても必ず 0（builder-pc、2026-12-23-0320-partial-aave-units）。
同じずれが、ほかの本番の単位にもあるかもしれない。

## 測定 1：本番用の契約を持つ清算の単位を全部しらべた（eth_getCode、最新、PC から公開ノード）
証拠の売り場（単位の EVIDENCE_POOLS）のコードにある呼び戻しの名前と、契約が持つ名前を比べた。

| 単位 | 売り場 | 答えられない | 中身 |
|---|---|---|---|
| fb_liq_aave_mantle | 10 | **10** | agni 5・fusionX 3・butter 2 |
| fb_liq_aavefork_mantle_d9a4 | 12 | **12** | agni 8・fusionX 2・butter 1 ほか（借り手は 1 人だけ） |
| fb_liq_hyperlend_hyperevm | 5 | 1 | 0x10e8c38b が algebra。0x1adb0221 は 46 バイトの代理の契約で未確認 |
| fb_liq_aavefork_arb | 3 | 1 | 0x7e928afb が pancake |
| fb_liq_aave2_eth | 5 | 0（1 本は未確認） | 0xf15fd4dc に知っている名前が無い |
| avax の 5 単位・aave2_poly_3f4a・aave3_linea・euler_hyperevm | 1〜6 | 0 | |

EVIDENCE_POOLS という表を持たない単位（morpho・moonwell・midnight・benqi など）と bsc_cb06（前の回に確認済み）は、この調べでは見ていない。

## 測定 2：12-05 の 1 つ前のブロック（104147106、借り手 0x6ceebbff…、借金 15,874 ドル）で再現
| | 元の契約 | 新しい契約 |
|---|---|---|
| 0x8fb12e95 → 0x36f66548 の道 | 理由なしの取り消し（呼び戻しが無い） | 払えるが、当時はプールが薄く換金不足（10・30・100 ドルとも。104147118・104147123 も同じ） |
| 単位自身の道探し（6 本）と額の選び方 | — | **30 ドル返して +1.502798 USDC**（butter の 0xfa608f52。ガス 786,249） |

builder-pc が手元だけの版で出した 1.50 と同じ。ガス代の前・先を越されなければの額。相手は同じ人を 2 ブロックおきに 5〜31 ドルずつ清算していた（104147107〜123 で 9 回）。

## 作ったもの
- 契約：fb_liq_aavefork_arb の写しに agniSwapCallback・fusionXV3SwapCallback・butterSwapCallback を足した。中身は 3 つとも uniswapV3SwapCallback と 1 文字も違わない。
  sha256:34801dfa45159da7e946a8c5c816b37fd021644d5136428623d2ee03bed2a371
- unit.py：fb_liq_aave_mantle の今の版（さかのぼり 1,500 万ブロックなど）の写し。借金 1,500 ドル以上は 30・10 ドルで全部の道を試し、良い 2 本だけ 100・300・半分・全額と増やす。
- テスト：3 つの名前それぞれのプールで清算 → 換金 → 返済が通る／元の契約では取り消し／プール以外から呼ぶと断る（anvil）。

## 判定役への依頼
作った役なので live/ai_reviewed.json にも live/ai_live.py の CALLBACKS（許す呼び戻しの一覧）にも載せていない。今は機械の関門で止まる。
1. 上の 3 つの関数を確かめて、CALLBACKS に 3 つの名前を足す。
2. fb_liq_aave_mantle_agni を審査済みに載せる（sha256 つき）。デプロイされたら fb_liq_aave_mantle は止めてよい（同じ市場で、今の契約では取れない）。
注意：12-20 の demote の理由は「借り手 66 人・割れた人 0・第三者の清算 0」。ふだんは静かで、値下がりの日だけ出る。12-05 は 121 件。

## 結論
見込みは小さい（6 件で 8.07 ドル、値下がりの日だけ）。ただ、今は同じ機会でも必ず 0。

## 次に見るもの
単位の debt_total_usd・candidates の result（SwapShort 以外）・sim_positive_step。hyperlend の algebra の道は、割れた人が出た日に取り消しの理由（revert_no_data）を見てから足す。
