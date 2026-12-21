# cx_eth_morpho_venue_split_scout（Codex 作り手、2026-12-21 13:47 JST）

## なぜ
Morpho Ethereumでは24時間に29件の清算があり、清算者0xd73690f4…が12件を取っているため、その担保換金先を起点にDEX間の価格差を利用している相手を探します。既存の清算実行単位とは対象を分け、同じ担保を異なるプールで売買した実取引の収支を調べます。

## まねる相手（根拠）
u_liq_missed / status/markets.json（根拠c）・morpho_ethereum・清算者 0xd73690f46181a145973e262c2e28703df900bbe1・Morpho Blue liquidate / Liquidate・24h 12件、市場29件、純益4.89 USD。型の出典 notes/sources/nomipoyo.md。個別の証拠取引は提示資料に未掲載のため、中継から取得して記録する。DEX間裁定の実績は未確認。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"sim_ok": false, "sim_net_usd": null, "calldata": null, "mode": "scout", "race": "unknown", "verified": 0, "head": 26676453, "scan": [26675734, 26676453], "pending": 0, "observed_liquidations": 0, "venue_candidates": [], "candidate_count": 0, "reason": "no_confirmed_split", "rpc_calls": 2}}

```

# Morpho Ethereum 清算者の換金先調査

## 仮説
u_liq_missed で24時間に12件を取った清算者の担保換金先から、同じトークンを別のDEXで逆方向に取引している事例を探す。市場全体の純益4.89ドルは清算者個人の裁定利益を示すものではない。

## 測定
中継で Liquidate と受領書を読み、借り手、前ブロックの保存値による健全度概算、返済額、担保、スワップ順、ガス、清算者のERC20純増減を記録する。異なるプールで同一ペアの逆方向取引が720ブロック以内に見つかった場合、実際の入出力量から価格差を記録する。取引時刻や数量の違いがあるため価格差だけでは利益に計上しない。

## 前後の比較
開始前の対象市場は24時間29件、対象清算者12件、市場純益4.89ドル、300秒超15件。新単位の観測件数、異なる換金先の数、逆方向取引の組数、同一取引内の組数、RPC呼び出し数、取得失敗数を24時間後に比較する。初期の検証済み利益は0ドル。

## 判定条件
独立した裁定収益を確認できる証拠取引が得られるまで観測限定とする。相手の清算収益とDEX間の収益を混同しない。今回は許可された型のscoutであり、実行契約、intents、試算プラスの計上はない。既存単位との関数単位の照合、RPC動作、コンパイルは未実施。
