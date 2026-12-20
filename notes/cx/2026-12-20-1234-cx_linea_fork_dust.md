# cx_linea_fork_dust（Codex 作り手、2026-12-20 12:34 JST）

## なぜ
Linea の Aave 系市場では、24時間に16件の清算があり、市場純益は17.36ドル、300秒を超えて残った清算は3件ありました。9件を取った清算者の受領書から担保・借入・返済額・換金プールを復元し、同じ条件で換金と返済まで成功する小口清算を探します。

## まねる相手（根拠）
u_liq_missed／status/markets.json（根拠c、個別のnotes/earnersノート名と証拠txは提示資料に未掲載）。市場 aave_auto_linea_0xc6ff96、linea、清算者 0x2ac721a69082d753db54e3229d82df7619fd1a03、Pool.liquidationCall(address,address,address,uint256,bool)、LiquidationCallイベント。24h 9件、市場16件、市場純益17.36 USD。証拠txと完全な市場アドレスは中継のログから取得して照合する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "latest": {"market": "aave_auto_linea_0xc6ff96", "peer": "0x2ac721a69082d753db54e3229d82df7619fd1a03", "samples": [], "sim_ok": false, "sim_net_usd": null, "calldata": null, "block": 32942579, "error": "'str' object has no attribute 'get'", "rpc_calls": 3}}

```

# Linea の Aave 系小口清算

## 仮説
u_liq_missed の aave_auto_linea_0xc6ff96 では、24時間の清算16件のうち3件が300秒を超えて残った。清算者 0x2ac721a69082d753db54e3229d82df7619fd1a03 が9件を取得した。市場全体の純益は17.36 USD。個人の純益と換金経路は未確認。

## 測定方法
- 中継で LiquidationCall を遡り、市場アドレスの先頭と清算者を照合する。証拠取引、直前ブロックの健全度、担保、返済額、FlashLoan、Swap を記録する。
- 今回の実装対象は WETH 借入、同一市場のフラッシュ、単一の V3 プールでの全量換金が受領書で確認できる場合に限定する。条件が違えば利益を計上しない。
- Borrow から借り手を集め、実例との健全度の差が0.05以内で、同じ担保と借入のある口座を試す。返済額は実例と現在の借入残高から制限する。
- 仮アドレスに実行コードと owner のストレージを設定し、run の eth_call と eth_estimateGas を実施する。返済後の WETH からガス代を引き、0.01 USD の余裕を超えた場合だけ intents を返す。
- 発見ブロックと実際の清算ブロック、取引順を比較する。won_race は先行して利益を確認できたという paper 上の推定であり、約定実績ではない。

## 前後比較
|指標|導入前|導入後24時間|
|---|---:|---:|
|市場の清算件数|16|未測定|
|300秒超の清算件数|3|未測定|
|対象者の清算件数|9|未測定|
|市場純益 USD|17.36|未測定|
|当単位の試算成功件数|0|未測定|
|当単位のガス後プラス件数|0|未測定|
|当単位の推定純益 USD|0|未測定|

## 未確認事項と結論
提示資料にはこの市場の完全なアドレス、証拠取引、換金経路がないため、実例の存在を実行時に確認する。WETH 借入と単一 V3 経路が実際に存在するかは不明。ファイル参照・コマンド実行禁止のため、コンパイルと RPC 試験は未実施。試算には runner の state に deployed_contract と reviewed_runtime_hash が必要で、現行 runner がこれらを渡すかは未確認。未供給時は観測のみとなり、試算成功や利益を計上しない。現時点で本番適合性と収益性は未判定。
