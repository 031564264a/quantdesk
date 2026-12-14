# ds_scout_liq_hyper_world（DeepSeek 作り手、2026-12-14 11:36 JST、new_scout）

## なぜ
既存の scout（liq_newchains・liq_priority_chains）とチェーンが重ならない優先チェーン（HyperEVM・Worldchain・Flare・Robinhood）で清算の稼ぎ手を探す。Aave 系 LiquidationCall と Compound 系 LiquidateBorrow の topic0 を research レーンで読み、繰り返す liquidator を返す。

## まねる相手（根拠）
scout のため固定の earner は無し。調べるイベント＝Aave v3 LiquidationCall（topic0 0xe413a321…5286）・Compound v2 LiquidateBorrow（0x298637f6…bb52）。利益は receipt の ERC20 Transfer 純増×実価格（llama→dexscreener）、値の取れないトークンが絡む tx は数えない下限。

## 試運転の結果
```
{"errors": 0, "error_detail": [], "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "earners": [], "scanned": {"hyperevm": {"from": 53840843, "to": 53841243, "logs": 0}, "robinhood": {"from": 137522510, "to": 137522910, "logs": 0}}, "chains_tried": ["hyperevm", "robinhood"], "note": "\u512a\u5148\u30c1\u30a7\u30fc\u30f3(HyperEVM/Worldchain/Flare/Robinhood)\u306e\u6e05\u7b97\u3092 research \u30ec\u30fc\u30f3\u3067\u8aad\u307f\u3001\u9001\u4fe1\u8005=liquidator \u306e ERC20 \u5b9f Transfer \u

```

# ds_scout_liq_hyper_world（scout）

## 仮説
objective が優先する HyperEVM・Worldchain・Flare・Robinhood は、既存 scout（liq_newchains・liq_priority_chains）とチェーンが重ならない清算の空白地帯。競争が少なく、小さな清算でも拾える liquidator がいるはず。

## 測定方法
- research レーンで topic0=Aave v3 LiquidationCall（0xe413a3…5286）/ Compound v2 LiquidateBorrow（0x298637…bb52）の eth_getLogs を 400 ブロック窓で取得。
- 各 tx の receipt から送信者(=liquidator)の ERC20 Transfer 純増を集計し、llama→dexscreener の実価格で評価。値の取れないトークンが絡む tx は利益を数えない（下限）。
- ガスは native 建てで gas_usd_avg に記録（USD 換算なし、いずれも数セント未満）。送信・署名はしない。

## 結論の見込み
最初は logs が 0 のチェーンが多い見込み。清算が窓に入れば送信者アドレスと count が取れ、値付けできた分だけ est_profit_usd_24h がプラスになる。

## 前後で比べる指標
- scanned.logs（0 から増えるか）
- earners 件数・priced=true 件数（0 から増えるか）
- errors（0 に近いか）、step 秒数（60 秒以内か）
- 既存 scout との重複がないか（チェーン名の集合）

