# ds_arb_paper_polygon（DeepSeek 作り手、2026-12-14 16:14 JST、fix_unit）

## なぜ
判定役の指示2にある ds_arb_paper_polygon を直す。第1脚の実見積もり出力量をそのまま第2脚の入力にして、往復の最終USDCと開始USDCの差からガスだけを引く（手数料の二重控除をしない）。0.5 USDC の確認と 100 USDC の推定を分け、同一往復の eth_call が無いので未検証として残す。

## まねる相手（根拠）
notes/earners/polygon-0xafd2e429.md（呼び出し先 0x25a4b842cb200e9148ff5a11babf80488c8d8b07、selector 0xd9f0f7f5、450 回/24h・推定 299.9975 ドル・平均ガス 0.003754 ドル）と notes/earners/polygon-0xb747a8d8.md（呼び出し先 0xcea0bb7dc9c3ec45036642153360cf179702019c、selector 0x2f139e4f、1700 回/24h）。どちらも scout の自動記録で関数名は未確認のため、本物かの判定は u_earner_verify と Opus に委ねる。

## 試運転の結果
```
{"errors": 4, "opportunities": 4, "est_net_usd": 0.0, "positive": 0, "block": 99017971, "detect_block": 99017971, "race": "unknown", "winner_block": null, "winner_tx_index": null, "gas_price_gwei": 275.0, "gas_usd_2swaps": 0.005147, "gas_units_assumed": 300000, "usdc_usd": 0.9998546542000001, "pol_usd": 0.06239141233508848, "priced_routes": 4, "sizes_usdc": [0.5, 100.0], "verified": false, "verified_reason": "leg_quotes_only_no_atomic_roundtrip_eth_call", "baseline_recorded_usd": 15.284118, "bes

```

# ds_arb_paper_polygon の修正（2026-12-14、判定役の指示 2）

## 仮説
前の版は、第1脚と第2脚を同じ開始額で別々に見積もっていた（第1脚の実出力を第2脚に入れていない）。
そのため往復の実額と合わず、+15.284118 ドル（2 件）は過大の可能性がある。第1脚の実出力を
そのまま第2脚の入力にすれば、手数料は getAmountsOut の出力量に織り込まれ、二重控除も消える。

## 測定方法
- 中継 paper/polygon で eth_blockNumber・eth_gasPrice を読み、同じブロックで測る。
- ルーターは V2 型の 2 社（quickswap_v2 0xa5E0…8ff、sushiswap_v2 0x1b02…506）だけ。
  買い→売りと売り→買いの両順を回す（両方向を別々に測る）。
- 中間トークンは WMATIC・WETH・USDC.e の 3 つ。開始額は 0.5 USDC（確認）と 100 USDC（推定）の 2 本。
- 純益 = (往復後 USDC 実額 − 開始 USDC) × USDC 実価格（coins.llama.fi）− ガス（実測 gasPrice×300000 units
  ×POL 実価格）。手数料は出力量に含まれるので引かない。
- 同一往復の eth_call（原子性の確認）は用意できないので verified=false と明記。
- race / detect_block / winner_block は、同じブロックの競合取引を見ていないので unknown / ブロック番号 / null。

## 前後で比べる指標
| 指標 | 前 | 後（次回以降） |
|---|---|---|
| 記録済みの利益 | 2 件 +15.284118 ドル（未確認） | 実見積もり best_net_usd_100 と opportunities |
| 検証 | verified なし相当 | verified=false（理由を明記） |
| 手数料の扱い | 二重控除の疑い | 出力量に織り込まれているので引かない |
| 確認と推定 | 混在 | 0.5 USDC と 100 USDC を別フィールドで分離 |

## 結論の見込み
V2 型 2 社のあいだの往復は、100 USDC でも数セント〜数十セントの範囲に収まる公算が大きい。
ガスを引いて 3 回連続プラスが出なければ「この手口は Polygon の V2 では取れない」と記録し、
同じ根拠で作り直さない（取れなかった記録）。

## 制約（正直に残す）
- ガスの units は 300000 の仮定。gasPrice と POL 価格は実測。
- ルーターのアドレスが死んでいれば opportunities 0 になる。そのときは addresses の確認を Opus に上げる。
- 送信・署名・鍵・ファイル操作はしない。読み取りは中継の paper レーンと coins.llama.fi だけ。

