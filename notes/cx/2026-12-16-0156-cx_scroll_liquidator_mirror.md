# cx_scroll_liquidator_mirror（Codex 作り手、2026-12-16 01:56 JST）

## なぜ
Scrollの清算者は24時間に9件を取得し、市場全体の推定純益は4.20ドル、11件中3件は300秒以上残っていた。本人の清算条件を中継から復元し、同じ条件の借り手に対する当方の清算取引を試算する。

## まねる相手（根拠）
u_liq_missed（根拠c） / aave_scroll / 0xb5038d255f58de29d10d2579a6d76bc3c434011e / liquidationCall(address,address,address,uint256,bool) / LiquidationCall / 24h 9件、市場純益4.20 USD。個別の証拠txは提示資料にないため実行時にログから取得し、確認前は機会を計上しない。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "sim_ok": false, "sim_net_usd": null, "calldata": null, "rpc_calls": 5, "logs_calls": 4, "logs_nonempty": 0, "blocks_scanned": 75, "race": "unknown", "attempts": [], "head": 36763755, "last_error": "eth_getLogs requires an API key. Get a free key at https://swiftnodes.io and retry.", "backlog_blocks": 125, "models": 0, "pending_evidence": 0, "status": "awaiting_verified_liquidation"}

```

# Scroll 清算者の条件追跡

## 仮説
u_liq_missed の aave_scroll では、0xb5038d255f58de29d10d2579a6d76bc3c434011e が24時間で9件を取得した。市場全体は11件、推定純益4.20ドル、同一ブロック2件、300秒超3件、未確認3件。市場純益を本人の利益には帰属させない。遅れても残る借り手を同じ条件で捕捉できるかを調べる。

## 測定方法
中継の最新ブロックから5ブロック手前まで、最大25ブロックずつ取得する。本人の LiquidationCall と receipt を照合し、証拠tx、プール、担保、借入、返済額、直前ブロックの健全度、Swap経路を保存する。別の借り手について健全度の差0.01以内、総債務0.5～2倍を暫定の照合条件とした。これは実測から確定した閾値ではない。

当方の固定paperアドレスから liquidationCall を eth_call する。本人のアドレスを送信者として再生しない。残高変化、価格、ガス、L1費用を確認できた場合だけ推定純益を計上する。評価額には受領担保の時価を使う。検出ブロック、時刻、実際の清算ブロック、取引順を記録する。won_race は送信可能時間の推定であり実際の約定ではない。

## 前後比較
導入前の市場観測値は11件/24h、300秒超3件/24h、推定純益4.20ドル/24h。当単位の導入後は未測定。24時間後に本人の証拠tx捕捉数、条件一致数、eth_call成功数、sim_ok、ガス後純益、won_race・lost_race・unknown、RPC回数、ログ範囲エラー、未処理ブロック数を比較する。

## 制約と結論
提供資料のみで作成し、未実行。現段階で試算できるのは通常担保を直接受け取るスワップなしの清算だけ。経路付き清算は記録して除外する。固定paperアドレスの残高・承認は用意していないため、資金不足でリバートする可能性が高い。eth_simulateV1またはL1費用を取得できない場合も純益は未確定とする。フラッシュ清算と利益不足時のリバートは未実装で、本番条件1Aは未達。利益の有無は未判定。
