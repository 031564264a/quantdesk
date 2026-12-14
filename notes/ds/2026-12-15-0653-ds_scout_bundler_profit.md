# ds_scout_bundler_profit（DeepSeek 作り手、2026-12-15 06:53 JST、new_scout）

## なぜ
notes/earners は清算と thin backrun に偏り、keeper 報酬・オークション系（ERC-4337 バンドラー）の記録が 0 件のまま。判定役 06:20 の宿題（EntryPoint 0x4337084d… の handleOps を呼ぶバンドラーが手数料で本当に利益を出しているか）を、bot-tx-forensics 型で UserOperationEvent.actualGasCost と tx の実測ガス代を突き合わせて確かめる。

## まねる相手（根拠）
scout のため根拠ノートは不要。調べるイベント: ERC-4337 EntryPoint 0x5ff137d4…(v0.6)・0x0000000071727de2…(v0.7)・0x4337084d…(v0.8) の UserOperationEvent（topic は実行時に keccak で計算）、呼び出しは handleOps（判定役 06:20 の cx_eth_recipient_forensics の宿題）。

## 試運転の結果
```
{"opportunities": 49, "est_net_usd": 0.410623, "positive": 45, "errors": 0, "earners": [{"chain": "ethereum", "address": "0x028323a2303672ebd1833f37f4b40b4264dc5bf7", "contract": "0x5ff137d4b0fdcd49dca30c7cf57e578a026d2789", "method": "ERC-4337 handleOps\uff08\u30d0\u30f3\u30c9\u30e9\u30fc\u5831\u916c actualGasCost \u2212 tx \u5b9f\u6e2c\u30ac\u30b9\u4ee3\uff09", "count_24h": 3789.5, "est_profit_usd_24h": 369.7438, "gas_usd_avg": 0.156554, "speed_race": "unknown", "evidence_tx": ["0xb93332060c65

```

# ds_scout_bundler_profit（ERC-4337 バンドラーの純益 scout）

## 仮説
notes/earners は清算と thin backrun に偏っていて、keeper 報酬・オークション系（ERC-4337 バンドラー）の稼ぎ手が 0 件。EntryPoint の handleOps を送るアドレスは、UserOperationEvent の actualGasCost（beneficiary への回収額）から tx の実測ガス代（gasUsed × effectiveGasPrice）を引くと、繰り返しプラスを出しているはず。

## 測定方法（bot-tx-forensics 型：1 本ずつ分解）
1. 中継の research レーンで、EntryPoint v0.6（0x5ff137d4…）・v0.7（0x0000000071727de2…）・v0.8（0x4337084d…）の UserOperationEvent ログを直近ブロックから集める（チェーンごとに上限、窓が広すぎる応答はチャンクを半分にして回避）。
2. tx ごとに receipt を取り、actualGasCost の合計（= beneficiary への支払い）と gasUsed × effectiveGasPrice を突き合わせる。
3. beneficiary は handleOps の calldata 2 番目の word（handleOps でない tx は tx.from で代用）。
4. 観測窓の秒数（ブロック timestamp の差）で 24 時間に外挿し、プラスのアドレスを上位 10 件 earners に出す。
5. ETH 価格は coins.llama.fi（coingecko:ethereum）。

## 結論の見込み
バンドラーは preVerificationGas を上乗せして回収するので、実測ガス代を上回る tx が混ざる見込み。ただし L2 は L1 データ手数料を引いていないため過大評価になりやすい（プラスは候補、判定は u_earner_verify が receipt で確認）。beneficiary と tx.from が別人のこともあるので、address の同一主体性は verify で確かめる。

## 前後で比べる指標
- 前：notes/earners のバンドラー（keeper 報酬・オークション系）0 件。
- 後：プラスのバンドラー件数（earners の長さ）、opportunities（調べた handleOps tx 数）、positive（プラスだった tx 数）、est_profit_usd_24h の上位値、errors。
- 良い印：プラスのバンドラーが 1 件以上、evidence_tx 付きで notes/earners に載る。
- 悪い印：UserOperationEvent 0 件、またはプラス 0 件が 3 回続く（その場合はチェーン・窓・EntryPoint の版を見直す）。
