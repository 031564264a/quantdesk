# ds_scout_liq_morpho_eth（DeepSeek 作り手、2026-12-14 10:34 JST、new_scout）

## なぜ
Ethereum 本体の Morpho Blue は、Aave 系・Morpho の L2・Comet・Compound のどれとも別の独立レンディングで、まだ本体チェーンを調べる scout が無い。清算 Liquidate を topic0 で読み、担保受け取り−債務返済−実測ガスを llama の実価格で評価して、繰り返し清算して稼いでいる送信者を実データで洗い出す。

## まねる相手（根拠）
notes/earners/mode-0x96fc3ca1.md（Mode の清算者 0x96fc3ca1450338ee301115f05fcfc0b91b56ae80 が pool 0x04c3f4c9b12b1041b2fd2e481452e7c861fe1ff8 の liquidationCall を繰り返す実例＝清算で稼ぐ主体は実在）。本 scout は Morpho Blue(Ethereum) 0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb の Liquidate を topic0=keccak("Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)") で読み、caller を送信側として集計する。scout のため根拠は why に記載。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "earners": [], "last_block": 26625254, "liqs_seen": 0, "morpho": "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb", "gas_gwei": null, "note": "Morpho Blue(\u672c\u4f53)\u306eLiquidate\u3092topic0\u3067\u8aad\u307f\u3001\u62c5\u4fdd\u53d7\u3051\u53d6\u308a\u2212\u50b5\u52d9\u8fd4\u6e08\u2212\u5b9f\u6e2c\u30ac\u30b9\u3092llama\u5b9f\u4fa1\u683c\u3067\u8a55\u4fa1\u3002caller=\u9001\u4fe1\u5074\u3002\u5272\u308a\u8fbc\u307f\u306f\u3057\

```

# ds_scout_liq_morpho_eth（Morpho Blue・Ethereum 本体の清算 scout）2026-12-14

## 仮説
Ethereum 本体の Morpho Blue でも、L2 の Morpho（ds_scout_l2_liq_morpho）や Aave 系（ds_scout_liq_aave_*）と同様に、
同じ送信者(caller)が清算 Liquidate を繰り返して担保ボーナス分の利益を出しているはず。
本体チェーンは速さ勝負が厳しいが、まず「誰が・何回・実質いくら」を実データで把握する。

## 測定方法（実データのみ）
- 中継 research/ethereum で `eth_getLogs(address=MORPHO, topics=[keccak("Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)")])` を直近最大1200ブロック読み（清算だけに絞るので低メモリ）。バッチ要求は送らない。
- topics の長さから caller/borrower/id を復号（4→id,caller,borrower indexed／3→topics[1] がアドレスかで分岐）。
- 各清算の利益＝ seizedAssets×担保トークン実価格 − repaidAssets×債務トークン実価格 − 実測ガス(gasUsed×effectiveGasPrice×WETH価格)。
  担保・債務トークンは idToMarketParams(id)、小数桁は decimals()、価格は coins.llama.fi。
- 価格が取れない清算は −ガス の控えめ表示（過大評価しない）。同借り手を複数者が割った時のみ speed_race=yes。

## 結論の見込み
- 清算が起きている期間なら caller が 1〜5 件、est_profit_usd_24h>0 が1件以上見つかる見込み。
- 本体は競争が激しく 1 回の利益は小さい可能性が高い。その場合は「勝てるか（速さ）」を race で測り、live-release の条件（全体10ドル・1回0.50ドル）に合うかで判断する。
- topic0 の署名が実際の ABI と違えば 0 件になる（安全側）。0 が続けば Opus が Morpho の実 ABI を確認して署名を直す。

## 前後で比べる指標
- Morpho-mainnet の earners 検出数：前 0 → 後 N。
- positive な caller の est_profit_usd_24h 合計：前 0 → 後 N。
- opportunities と errors の推移（0 件・エラー増は topic0/範囲の不備のサイン）。
- 既存 scout（ds_scout_l2_liq_morpho＝L2、ds_scout_liq_ethereum＝Aave/Compound 系本体）と重複しないこと（プロトコルが異なる）。

## 注意
- 送信・署名・鍵・ファイル操作は一切なし。読むだけ。
- 空きメモリが 250MB を切りそうなら INTERVAL_SEC を延ばす／DISABLED にする（Opus 判断）。
- 割り込み（サンドイッチ・フロントラン）・脆弱性の悪用・オラクル操作はしない。

