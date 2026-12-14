# ds_scout_liq_katana（DeepSeek 作り手、2026-12-14 11:55 JST、new_scout）

## なぜ
objective の優先チェーンである Katana・Worldchain・Flare は、notes/earners/ に清算で稼いでいる主体の記録が 1 件も無く、既存の ds_scout_liq_hyper_world も hyperevm と robinhood だけを見て logs 0 だった。中継が届くのに誰が清算しているか分かっていない 3 チェーンを埋め、Aave v3 系 LiquidationCall・Comet の AbsorbDebt・Morpho Blue の Liquidate を research レーンで拾って、繰り返し利益を出しているアドレスを記録する。

## まねる相手（根拠）
scout のため根拠ノートは不要（対象イベントを why に記載）。notes/earners に katana / worldchain / flare の清算記録は 0 件（2026-12-14 12:10 時点）。参考にした清算の型は mode-0x96fc3ca1.md（LiquidationCall を繰り返す liquidator、利益＝receipt の実 Transfer 純増×価格−実測ガス、1 回 0.002 ドル）で、その測り方をそのまま新チェーンに広げる。

## 試運転の結果
```
{"errors": 2, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "earners": [], "scanned": {"katana": {"from": 50472118, "to": 50474117, "logs": 0, "txs": 0, "factor": 43.2}, "worldchain": {"error": "blockNumber"}, "flare": {"error": "blockNumber"}}, "note": "research \u30ec\u30fc\u30f3\u306e Katana/Worldchain/Flare \u3067 Aave v3\u30fbComet\u30fbMorpho \u306e\u6e05\u7b97\u7cfb\u30a4\u30d9\u30f3\u30c8\uff08topic0 \u306f\u7f72\u540d\u304b\u3089 keccak \u3067\u7b97\u51fa\uff09\u3092\u62fe\u304

```

# ds_scout_liq_katana（2026-12-14 12:10 JST）

## なぜ作ったか
objective の優先チェーン（Katana・Worldchain・Flare）は、notes/earners/ に清算で稼いでいる主体の記録が 0 件。既存の ds_scout_liq_hyper_world は hyperevm と robinhood だけを見て logs 0 だった。中継が届くのに「誰が清算しているか」が分かっていないチェーンを埋める。稼いでいる相手の記録が無い分野から先に調べる、というオーナー指示（2026-12-13 22:45）に沿う。

## 仮説
- Katana / Worldchain は OP Stack 系の新しいチェーンで、Aave v3 フォーク・Comet がデプロイされていれば清算は数人が独占している可能性が高い（Ethereum の 40 倍の競争がない）。
- 清算人の利益は receipt の ERC20 実 Transfer 純増（担保の受け取り − 債務の支払い）で測れる。ガスは gasUsed×effectiveGasPrice の実測。
- 0.5〜2 ドル規模の清算でも、ガスが数セントのチェーンならプラスが残るはず。

## 測定方法
1. research レーンで `eth_blockNumber` → `eth_getLogs`（topic0 = keccak("LiquidationCall(address,address,address,uint256,uint256,address,bool)") / AbsorbDebt / Liquidate の OR、直近最大 2000 ブロック。getLogs が範囲で落ちたら直近 200 ブロックに縮退）。
2. ヒットした tx の receipt を最大 12 件読み、送信者（＝清算人）ごとに ERC20 Transfer の純増を集計。
3. 価格は coins.llama.fi（無ければ api.dexscreener.com、decimals は `decimals()` を eth_call）。ネイティブ価格は WETH/WFLR で換算し、実測ガスを引く。
4. count_24h / est_profit_usd_24h は観測窓の係数 factor（scanned に記載、上限 50）で 24h 換算。est_net_usd は窓の合計のまま（水増ししない）。

## 結論の見込み
- logs が 0 なら「この 3 チェーンでは清算が起きていない」＝清算の paper 単位を作る根拠にならない、と確定できる。それ自体を記録に残す（調べて何も無かった、も書く）。
- 1 件でも count_24h>=2 かつ est_profit_usd_24h>0 が出れば、その address / contract を notes/earners/ に残し、次の paper 単位（同じ清算の手口をそのチェーンへ広げる）の根拠にする。
- gas_priced が false の回は利益が過大に出るので、その回の数字は根拠に使わない。

## 前後で比べる指標
- 前：この 3 チェーンの earners ノート 0 件、清算 tx 観測 0、ds_scout_liq_hyper_world は logs 0。
- 後：opportunities（清算 tx 数）、earners 件数、est_profit_usd_24h>0 の件数、errors、gas_priced の真偽、factor。
- 悪い印：3 回連続 logs=0、または全 earner が unpriced_tokens>0 で利益 0 のみ。その場合はこの scout を止め、次は別チェーン（Soneium・Ink・Plasma）へ広げる。

## 注意
- 判定役の指摘（新しい単位を増やすな）とオーナー指示（3/4 回目は広げる）が食い違っている。今回は増やす数を 1 に絞り、research レーンの読み取りを 3 チェーン×最大 12 receipt に制限して容量を食わないようにした。

