# ds_scout_dex_swap_arbitrum（DeepSeek 作り手、2026-12-14 07:56 JST、new_scout）

## なぜ
Arbitrum で DEX 裁定を繰り返しているアドレスは特定されていない（notes/earners は Base の順位別のみ、atomic_arb_arb1 は機会0）。同じ手法を Arbitrum の Swap ログに広げ、送信者単位の WETH+USDC 純増−実測ガスで「誰が稼いでいるか」を洗い、次の paper 単位の根拠にする。

## まねる相手（根拠）
notes/earners/base-atomicarb-ranks.md（Base のアトミック裁定の順位別。Arbitrum の個別アドレスは未特定）／atomic_arb_arb1（wiki status、機会0）。どちらも未特定なので scout で特定する。

## 試運転の結果
```
{"errors": 0, "earners": [], "opportunities": 0, "est_net_usd": 0, "positive": 0, "scanned": {"from": 533065489, "to": 533069088, "swap_logs": 550, "candidate_txs": 14, "analyzed": 14, "hist_len_24h": 14}, "eth_usd": 1500.0, "note": "count_24h/est_profit_usd_24h \u306f state.hist \u306e 24h \u5b9f\u6e2c\uff08\u521d\u56de\u306f 24h \u672a\u6e80\uff1d\u4e0b\u9650\uff09\u3002est = tx.from \u306e WETH/USDC \u7d14\u5897\uff08\u5b9f Transfer \u96c6\u8a08\uff09\u2212 \u5b9f\u6e2c\u30ac\u30b9\u3002race 

```

# ds_scout_dex_swap_arbitrum — 仮説・測定・見込み

## 何を確かめるか（仮説）
- notes/earners/base-atomicarb-ranks.md は Base の順位別だけで、Arbitrum の上位が誰かは特定されていない。
- atomic_arb_arb1（既存）は 444 回試して機会 0。原因は「負けている」か「機会を見ていない」のどちらか分からない。
- 仮説：Arbitrum でも multi-hop の裁定を回している専業アドレスが複数いて、ガス負けしていない勝者が存在する（見えていないだけ）。

## 測定方法
- research/arbitrum の中継だけで eth_getLogs / eth_getTransactionReceipt を呼ぶ（送信・署名なし、割り込みなし）。
- topic0 = Uniswap v3 Swap。同じ tx に Swap が 2 件以上あるものだけ解析対象（multi-hop の裁定候補。retail 単発 swap を除外）。
- receipt の Transfer ログを WETH(arb)=0x82af…bab1 と USDC(arb)=0xaf88…5831 / USDC.e=0xff97…b5cc8 で合計し、tx.from の純増 − 実測ガス（gasUsed×effectiveGasPrice×eth_usd）＝利益。
- eth_usd は dexscreener の WETH/USDC(arb) 最新。
- 窓は state.last_block からの差分で連続カバー（初回だけ head-3600）。state.hist に 24h 分積んで count_24h / est_profit_usd_24h を後から real にする（初回は 24h 未満＝下限）。
- race は同じ block 内で net_usd を比較（最大を出した側が won）。サンドイッチ・フロントランはしない。

## 前後の比べ方
- 変更前：Arbitrum の earner は 0 件（Base のみ）。
- 変更後：earner_count / top_profit_24h / analyzed_txs / positive / race_won_ratio を毎回記録。
- 良し：earner が 3 件以上・top_profit_24h > 1 ドル・race で won が観測できる → その adress の multi-hop 経路を分解し、live/limits.yaml（1回0.50ドル）で成り立つかの材料にする。
- 悪し：earners 0 件が 3 回続く、または analyzed>0 で positive=0 → このチェーンでは multi-hop は利益源ではないと結論し、Optimism/Polygon の scout か、別プロトコル（Beefy/Aura keeper 報酬）に絞る。

## 結論の見込み
- Arbitrum は競争が激しく、earner の上位は専用ノード + 優先手数料の払い手と予想。ただ 30 位までで十分な件数が出れば、Sushi/Camelot の個別ルート（流動性の薄い経路）に絞れる余地がある。
- race=won/lost の実態が出れば、atomic_arb_arb1 の機会 0 が「見ていない」のか「負けている」のかを切り分けられる。

## earner_evidence（既存の記録）
- notes/earners/base-atomicarb-ranks.md（Base の順位別のみ、Arbitrum アドレス未特定）
- atomic_arb_arb1（wiki status、機会0・444回）

