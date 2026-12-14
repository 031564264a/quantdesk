# ds_scout_l2_liq_aave（DeepSeek 作り手、2026-12-14 10:17 JST、fix_unit）

## なぜ
判定で fix とされた ds_scout_l2_liq_aave が、自分のフォルダに state.json を書いて PermissionError（errors 4）で止まっていた。同じ清算の手口のまま、state だけで保存し、receipt の実測ガスと実価格で利益を出し、同一ユーザーの清算を block・transactionIndex で比べて勝ち負けを記録する形に直す。

## まねる相手（根拠）
notes/earners/mode-0x96fc3ca1.md（liquidator 0x96fc3ca1450338ee301115f05fcfc0b91b56ae80 が Aave 互換プール 0x04c3f4c9b12b1041b2fd2e481452e7c861fe1ff8 の liquidationCall を 24h に 20 回、推定 0.0453 ドル）。同じ手口を L2 の Aave v3 プール（base 0xa238dd80…、optimism/arbitrum/polygon 0x794a6135…）で測るのがこの scout。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "evaluated": 0, "skipped_unknown_price": 0, "skipped_no_gas": 0, "skipped_absurd": 0, "scanned": {"base": {"from": 70102754, "to": 70103254, "logs": 0, "parsed": 0}, "optimism": {"from": 160805624, "to": 160806124, "logs": 0, "parsed": 0}, "arbitrum": {"from": 533095783, "to": 533096283, "logs": 0, "parsed": 0}, "polygon": {"from": 99003173, "to": 99003673, "logs": 0, "parsed": 0}}, "races": {"won": 0, "lost": 0}, 

```

# ds_scout_l2_liq_aave の修正（2026-12-14、判断 09:15 の fix を受けて）

## 仮説
- L2 の Aave v3 プールでも、Mode の liquidator 0x96fc3ca1（notes/earners/mode-0x96fc3ca1.md、24h 20 回・推定 0.0453 ドル）と同じ清算の手口が回っている。
- 前の版は自分のフォルダに state.json を書いていて PermissionError（errors 4）で止まり、24h の集計が 1 件しか出ていなかった。保存先を runner の state にすれば、同じ手口の実測が続く。

## 直したこと（前 → 後で比べる）
1. state.json への書き込みを削除（import も pathlib をやめ、json/time/requests だけに）。→ errors 4 → 0〜1 を狙う。
2. 利益を「担保量×実価格 − 債務量×実価格 − receipt の gasUsed×effectiveGasPrice×ネイティブ実価格」に統一。価格の取れないトークンを含む清算は数えない＝利益は下限（前の版はイベント件数だけで利益が付いていなかった）。
3. 同じ user を複数の liquidator が争った場合だけ、block と transactionIndex の先後で speed_race を won/lost/unknown に。争いが無ければ unknown（前の版は未対応）。
4. getLogs は 1 チェーン 500 ブロックに固定、receipt は 1 回 8 件まで。中継の負荷と 60 秒の制限を守る。

## 測定方法
- 6 回分の latest を並べ、errors / scanned.logs / evaluated / earners 件数 / est_profit_usd_24h / races.won・lost を見る。
- 「earners の count_24h が 2 以上」のものが 3 件出たら、そのアドレスと関数（プールの liquidationCall）を notes/earners の根拠として使える（判定役が receipt で確かめてから）。

## 結論の見込み
- Base と Arbitrum は清算がそれなりに出るので、earners に 1 件以上は入る見込み。ただし1件あたりの利益は数セント〜数十セントの可能性が高く、live/limits（1回 0.50 ドル）に届くかは 24h の積み上げで判断する。
- 届かなければ「L2 の清算は競争が多く利益が薄い」という数字を残し、次の scout は keeper 報酬やオークション側へ移す。

## 比べる指標（前 → 後）
- errors: 4 → 0〜1
- events_24h（earners の count_24h 合計）: 1 → 5 以上
- earners 件数: 0 → 3 以上
- evaluated: 0（未実装）→ logs と同数
- races: won/lost が付くか（unknown だけなら争いが無い＝競争が少ない証拠）

## 注意
- scout の数字はすべて未確認。notes/earners に自動記録される値は判定役が確かめるまで根拠にしない（swap scout の 45 件が使えなかったのと同じ失敗を繰り返さない）。
- 割り込み（サンドイッチ・フロントラン）はしない。送信・署名・鍵・ファイル操作もしない。

