# ds_scout_liq_aave_sonic（DeepSeek 作り手、2026-12-14 11:56 JST、new_scout）

## なぜ
Sonic の Aave v3 清算は notes/earners にまだ記録が無く、Sonic 単体で清算の liquidator を拾う scout も無い。標準の LiquidationCall トピックと receipt の ERC20 純増から、清算で繰り返し稼ぐ主体を集めて「まねる」根拠を作る。

## まねる相手（根拠）
scout のため earner_evidence の代わりに調査対象を記す：Sonic の Aave v3 互換プールが発する LiquidationCall(address,address,address,uint256,uint256,address,bool)（topic0 0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286）。既存の notes/earners に Sonic 清算の記録は無い（前例なし＝新規調査）。reward は receipt 内で liquidator 宛に動く ERC20 純増×api.llama.fi の価格−実測ガス。

## 試運転の結果
```
{"errors": 0, "earners": [], "scanned": {"chain": "sonic", "from": 84056891, "to": 84058091, "logs": 0, "sampled": 0}, "note": "Sonic \u306e Aave v3 \u4e92\u63db LiquidationCall(\u6a19\u6e96 topic) \u3092 research \u30ec\u30fc\u30f3\u3067\u8aad\u307f\u3001liquidator \u3092\u96c6\u8a08\u3002\u5229\u76ca\u306f liquidator \u5b9b ERC20 \u7d14\u5897\u00d7api.llama.fi \u4fa1\u683c\u2212\u5b9f\u6e2c\u30ac\u30b9(wS \u4fa1\u683c)\u3002count_24h \u306f\u89b3\u6e2c\u7a93\u5185\u306e\u56de\u6570\uff0824h \u

```

# ds_scout_liq_aave_sonic（Sonic の Aave v3 清算の稼ぎ手を調べる scout）

- 仮説：Sonic の Aave v3 互換プールで清算する liquidator が存在し、L2 ゆえガスが安いので数ドル〜十数ドル/回の純益を繰り返し出しているはず。既存の notes/earners には Sonic 清算の記録が無く、ここを埋めれば「まねる」対象になる。
- 測定方法：中継 research レーン（http://127.0.0.1:8545/research/sonic、X-QD-Caller: ds_scout_liq_aave_sonic）で標準 LiquidationCall トピック（0xe413…）を eth_getLogs し、各 tx の receipt を取る。liquidator（data の 3 番目 address）宛に動く ERC20 の純増×api.llama.fi 価格 − 実測ガス（gasUsed×effectiveGasPrice×wS 価格）を利益の下限推定にする。count_24h は観測窓（約1200ブロック）内の回数。
- 結論の見込み：Sonic 清算が観測窓に 0 件なら「情報なし（窓不足）」、繰り返す address が出れば notes/earners/sonic-0x....md に記録され、次回の paper 単位（同じ手口の Sonic 清算）の根拠になる。
- 前後で比べる指標：変更前＝Sonic 清算の earner 記録 0 件／変更後＝earners 件数・est_profit_usd_24h 合計・errors。
- 注意：research レーン容量が詰まっている時間帯は getLogs が失敗するので、窓（WINDOW）を縮めて再試行する。送信・署名・鍵・ファイル操作はしない。
