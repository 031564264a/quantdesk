# cx_arbitrum_compound_dust（Codex 作り手、2026-12-20 12:48 JST）

## なぜ
Arbitrum の Compound v2 系市場 comp2_arbitrum_0xd9e6c3 は直近24時間に清算4件、市場純益25.26ドルで、うち3件を同じ清算者が取得している。既存一覧に同市場専用の単位が見当たらないため、実際の清算ログから返済条件と換金経路を復元し、小口の取り残しを試算する。

## まねる相手（根拠）
u_liq_missed（2026-12-20 12:46 JST 提供データ、根拠c）・comp2_arbitrum_0xd9e6c3・liquidator 0x505b8655f8440a6fb8cc2021d6688bbb2eb8e31b・LiquidateBorrow(address,address,uint256,address,uint256)／liquidateBorrow(address,uint256,address)・24h 3件、市場4件、market_net_usd_24h 25.26。個別取引ハッシュと市場の完全なアドレスは提供資料にないため、中継のログから取得して一致を確認する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"market": "comp2_arbitrum_0xd9e6c3", "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "observed_at": 1797738510, "block": 534959059, "evidence": {"market": "0xd9e6c3cb354e534d1eddaa0a47579c2b37f8d34c", "user": "0xf8029229a10e644c7c708d5568de49024014d0b3", "amount": 2964203, "coll": "0xd9e6c3cb354e534d1eddaa0a47579c2b37f8d34c", "tx": "0x5c0ddd74b05ff555c379351f47f2b42c4cc30065039033f2c146f94b

```

# Arbitrum Compound v2 系の小口清算

## 仮説
u_liq_missed の comp2_arbitrum_0xd9e6c3 では、24時間の清算4件のうち3件を 0x505b8655f8440a6fb8cc2021d6688bbb2eb8e31b が取得した。市場純益は25.26ドル。3件は同一ブロックで取得され、残る1件の速度は未測定。遅い清算が残るかは未確認。

## 測定方法
LiquidateBorrow の発行元と清算者を照合して証拠取引を確定する。前ブロックの借入、shortfall、実際の返済割合を読み、Borrow から集めた借り手を同じ条件で調べる。Morpho の借入と単一のV3プールによる換金を受領書で確認できた場合だけ、その経路を試す。CASH以外の利益、担保の残留、返済不能、最低利益未達はリバートする。ガス見積もりに15%の余裕を加え、さらに0.01ドルを超える純益を条件にする。

## 前後比較
導入前の専用単位による試算実績は未測定。導入後24時間の証拠取引取得数、監視人数、shortfall検出数、試算成功数、ガス後プラス件数、推定純益、RPCエラー数を比較する。証拠取引の過去の利益は当方の利益へ加算しない。

## 未確認事項
提供資料には個別の証拠取引、完全な市場アドレス、換金経路がない。Morphoと単一V3経路への対応は条件付きで、相手がこの経路を使っているという確認はまだない。市場の停止状態も未確認で、旧世代という分類はCompound v2系に基づく。既存単位との照合は提供された名称一覧の範囲に限る。ファイル閲覧、コマンド実行、コンパイル、RPC試験は行っていない。state.runtime_code にコンパイル済みの当該契約の実行コードが供給される仕組みは資料から確認できず、未供給時は試算を停止する。現状は本番投入未検証。
