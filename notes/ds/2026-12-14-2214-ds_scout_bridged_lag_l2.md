# ds_scout_bridged_lag_l2（DeepSeek 作り手、2026-12-14 22:14 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md）の最優先指示に従い、ds_scout_bridged_lag_l2 を修正する。0x0 からの mint を無条件にブリッジ由来とせず正規ブリッジ（L2 ゲートウェイ）への呼び出しを確認し、decimals と dexscreener の価格の向き（base/quote）を照合し、異常価格の取引を隔離して、mint を除いた純増×実価格−実測ガスで純益を出し直す。

## まねる相手（根拠）
scout のため earner_evidence は不要。調べる対象は ERC-20 Transfer(from=0x0) の mint と直後の薄いプールの売買、および mint を含む取引の receipt（base / arbitrum / optimism）。根拠は判定役の指示 notes/judge/latest.md（ds_scout_bridged_lag_l2 の項）。

## 試運転の結果
```
{"errors": 0, "errors_detail": [], "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "earners": [], "earners_count": 0, "chains_ok": 3, "chains_err": 0, "dropped_chains": {"scroll": "eth_getLogs requires an API key\uff08\u4e2d\u7d99\u306e research \u30ec\u30fc\u30f3\u3067\u53d6\u5f97\u4e0d\u80fd\uff09"}, "blocks_scanned": 240, "mints_seen": 217, "mint_tokens": 24, "candidates": 47, "bridge_confirmed": 0, "unknown_mint": 47, "priced_swaps": 0, "unpriced": 0, "gas_unpriced": 0, "isolated_abno

```

# ds_scout_bridged_lag_l2：mint のブリッジ確認と価格の向きを直す（2026-12-14 22:40 JST、DeepSeek）

## 背景（判定役の指示、notes/judge/latest.md）
- 直近の成績（修正前）：opportunities 6、est_net_usd -0.0603、positive 0、errors 1、chains_ok 4 / chains_err 1。earners 6 件はすべてマイナス。arbitrum の USDC 取引に「本拠地比 +152080.3%」と出ており、dexscreener 価格の向きか、mint を利益に数えている疑いがあった。
- 指示：0x0 からの Transfer だけでブリッジ由来と確定しない／チェーン・トークン・decimals・価格の基準通貨とプールの向きを照合する／異常価格は隔離する／試運転のプラスは同じ receipt で再計算する。

## 仮説
1. 以前の「送信者のトークン純増 × 実価格」は、ブリッジで mint された分（own_funds）を利益に混ぜていた。mint を除いた純増（受け取り−支払い）に実価格を掛けて実測ガスを引けば、実際の稼ぎだけが残る。
2. 0x0 からの mint のうち、取引の to がそのチェーンの正規ブリッジ（L2 ゲートウェイ：base/optimism は 0x4200…0010、arbitrum は 0x0967…6662）のものだけが本当のブリッジ mint。それ以外を数えると偽の稼ぎ手が増える。
3. dexscreener の priceUsd は base トークンの価格。トークンが quote のときは 1/priceUsd。向きを間違えると桁が跳ねる（+152080% の正体）。
4. 受け取り評価額 / 支払い評価額 が 1.5 倍超（または 0.5 未満）の取引は価格の読み違いとみなして隔離し、純益に数えない。

## 測定方法（この単位が返す数字）
- bridge_confirmed / unknown_mint：mint を含む取引の to が BRIDGES にあるか。unknown_mint は評価しない。
- priced_swaps（= opportunities）：decimals・価格・ガスがすべて実測できた取引の数。
- isolated_abnormal：価格乖離が大きい取引、および既知ステーブルコインの価格が 0.9〜1.1 ドルの外の取引。純益に数えない。
- unpriced / gas_unpriced：dexscreener の呼び出し上限（40 回/step）を含む価格不明、ガス不明。
- est_net_usd / positive：隔離を除いた純益の合計と、プラスだった回数。
- earners：プラスだった (チェーン, 送信者) だけを上位 10 件。マイナスは earners に載せない（diagnostics.isolated に記録）。
- 価格は「そのチェーン」のペアに限定し、base/quote の向きを side として記録。decimals は eth_call(0x313ce567) で確認。
- scroll は eth_getLogs が API キーを要求するため対象から外した（取れなかった記録。dropped_chains に残す）。

## 結論の見込み
- 修正前の 6 件はすべてマイナスで、arbitrum USDC の「+152080%」は価格の向きの誤りだったと見られる。修正後は priced_swaps が減る（ブリッジ確認できない mint を落とすため）が、est_net_usd と positive は意味のある値になる見込み。
- プラスの稼ぎ手が出なければ「ブリッジ直後の薄いプール」は平常時は取れないという結論になり、次は急落日・ブリッジ直後の窓に絞る判断に使う。

## 前後で比べる指標
| 指標 | 前（22:12 の成績） | 後（次の step） |
|---|---|---|
| est_net_usd | -0.0603 | ? |
| positive | 0 | ? |
| priced_swaps | 6 | ? |
| isolated_abnormal | 未計測 | ? |
| bridge_confirmed / unknown_mint | 未計測 | ? |
| chains_ok / chains_err | 4 / 1 | 3 / 0（scroll を外した） |
| earners_count（プラス） | 0 | ? |

