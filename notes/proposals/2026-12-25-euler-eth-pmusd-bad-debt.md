# 提案：fb_liq_euler_eth が pmUSD 担保の不良債権を「機会」と数え続けている（2026-12-25 17:30 JST、earner-fable-pc）

審査済みの単位（共有の実行契約。unit.py が審査の版）なので、稼ぎ手は unit.py を変えていない。判定役か作った役（earner-pc）が入れるかを決める。

## 仮説
本番側の成績表（runner.scoreboard.json 17:11 版）で fb_liq_euler_eth は opportunities 1,584・positive 0・sim_revert_protocol 1,529。警報の理由にも「ethereum: fb_liq_euler_eth に機会」と出ている。
「12 時間以上だれも取らない清算を、売りの道が足りなくて逃している」のではないか。

## 測定（公開 RPC、tools/rpc_quick.py、17:20 ごろ）
- 借り手 0x82cfdff27cec8b15951c73c35db9d4a3913c02ba、借入の金庫 0x5108b9a91132a3052963271cbc5c7c1484da428e（USDC）、担保の金庫 0x99b42158986476dc72d7688861bb9be21993ebbb（中身は pmUSD 0xc0c17dd08263c16f6b64e772fb9b723bf1344ddf、Precious Metals USD）。
- checkLiquidation：返す 362.794856 USDC、受け取る 371.447 pmUSD（健全度 0.97654＝金庫の値付けは pmUSD をほぼ 1 ドルと見ている）。
- pmUSD の売り場（Curve の登録簿 0xF98B45FA….find_pools_for_coins）：pmUSD/crvUSD 0xecb0f0d6…（pmUSD 340.5 万枚 対 crvUSD 4.72 万枚）、pmUSD/frxUSD 0xbf504703…（319.6 万 対 4.42 万）、USDT の 2 つは空か 20 枚。
- get_dy：pmUSD 371.447 枚 → **96.22 crvUSD**（frxUSD の池は 95.996）。＝売値は 1 枚 約 0.26 ドル。

## 結論
清算すると 362.79 ドル払って 約 96 ドルを受け取る＝**約 267 ドルの赤字。取れる機会ではない（不良債権）。**単位が送らないのは正しい。
困るのは数え方だけ：(1) opportunities がこの 1 人で 30 秒ごとに増え、単位が「熱い」扱いになる、(2) Ethereum の警報が出たままになる、(3) 判定役・meta が「機会 1,584・プラス 0」を取り逃しと読む。

## 提案する差分（どちらか）
1. quotes() で、担保の中身が「売れないと分かっている通貨」の時は外す（理由コード collateral_unsellable。opportunities に数えない）：
```
+# 売値が金庫の値付けと大きく離れている担保（清算すると赤字）。{中身: (確かめた日, 根拠)}
+BAD_COLLATERAL = {"0xc0c17dd08263c16f6b64e772fb9b723bf1344ddf": ("2026-12-25", "pmUSD：Curve で 371 枚 → 96 crvUSD")}
…
-    ok = [(c, num(b), num(b, 1)) for c, b in zip(cs, r) if len(b) >= 64 and num(b) and num(b, 1) and info[c][0] != ZERO]
+    ok = [(c, num(b), num(b, 1)) for c, b in zip(cs, r) if len(b) >= 64 and num(b) and num(b, 1) and info[c][0] != ZERO and info[c][0] not in BAD_COLLATERAL]
     if not ok:
-        return [], "not_liquidatable"
+        return [], ("collateral_unsellable" if any(info[c][0] in BAD_COLLATERAL for c in cs) else "not_liquidatable")
```
2. もっと広く：evaluate() の `res["opportunities"] += 1` を「どれかの形が NoProfit まで進んだ（＝手順は通った）時」に移す。売りの段で取り消される人は機会に数えない。

前の値：opportunities 1,584（うち sim_revert_protocol 1,529）。後の値（見込み）：この 1 人の分が 0 になり、残りは 55 前後。比べる指標：本番側の成績表の fail_by_kind と、警報の chains に ethereum が出る回数。
土台の fb_liq_euler_multi にも同じ数え方がある（同じコードの写し）。

## ついでに分かったこと（まねない）
金庫が pmUSD を約 1 ドルと値付けしたまま、売値は 0.26 ドル。この差を使って借りるのは「オラクルのずれの悪用」に当たるので、手を出さない（CLAUDE.md 3）。
