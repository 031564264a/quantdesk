# 提案：Avalanche の Aave V4 の清算（fb_liq_aave4_avax）の売り方を直す（2026-12-25、earner）

本番の unit.py・live/ は変えていない。数字は過去のブロックでの試算で、実現した額ではない（notes/fb/2026-12-25-aave4-split-sell.md）。

## 案 1（小さい直し）：WAVAX → USDC の池の候補を 2 つから 3 つにする
**前 → 後**（1 つ前のブロックの試算、手残り）：0xff7d976e 23.14 → 101.63 ドル。0x02b6d638 1,402.68 → 1,402.68、0xdf3c48ca 947.36 → 947.36（変わらない）。
**測れなかったもの**：0x4e8bff0a・0xf90b9d4f・0x478703c8・0x915aae48 は、公開ノードのガスの上限に当たって失敗した（out of gas）。道の数が 18 → 27 に増えて 1 回の読み取りが重くなったためとみている（推定）。0xe732a2b1 は読み取りの回数の上限で未測定。**入れる前に、サーバーの中継で 3 段の道（BTC.b → WAVAX → USDC → USDt）が失敗しないことを確かめる。**
```diff
-MAX_ROUTES = 18
+MAX_ROUTES = 27
@@ find_routes
-            routes += [[[*x, mid], [*y, debt]] for x in pools(coll, mid)[:2] for y in pools(mid, debt)[:2]]
+            routes += [[[*x, mid], [*y, debt]] for x in pools(coll, mid)[:2] for y in pools(mid, debt)[:3]]
-        routes += [[[*x, WNATIVE], [*y, USDC], [*z, debt]] for x in pools(coll, WNATIVE)[:2] for y in pools(WNATIVE, USDC)[:2] for z in pools(USDC, debt)[:2]]
+        routes += [[[*x, WNATIVE], [*y, USDC], [*z, debt]] for x in pools(coll, WNATIVE)[:2] for y in pools(WNATIVE, USDC)[:3] for z in pools(USDC, debt)[:2]]
```
契約は変わらない。分けて売る効果と LFJ の池は入らない。

## 案 2（本命）：分けて売る版に切り替える
fb_liq_aave4_split_avax（いまは止めてある試算用）を使う。返す額が 5 千ドル以上の件で、1 本の道より中央値 +19%。契約は共有の実行契約で足りる。
切り替える前に要ること：
1. サーバーで試算だけ動かし、1 回にかかる時間と、清算が起きた時に失敗しないことを見る（いまは ENABLED = False）。
2. Avalanche に共有の実行契約が置かれているかを確かめる（未確認）。
3. live.yaml（shared: executor）を付け、作った役とは別の役が審査する。
4. fb_liq_aave4_avax と 2 本同時に本番で動かさない（同じ人を 2 回清算しようとする）。

## 決めてもらうこと
本番に出すかどうか、案 1 を先に入れるか、案 2 まで待つか。
