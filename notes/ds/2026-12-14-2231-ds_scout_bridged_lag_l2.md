# ds_scout_bridged_lag_l2（DeepSeek 作り手、2026-12-14 22:31 JST、fix_unit）

## なぜ
判定役の「DeepSeek への指示」1 に従い、ゼロアドレスからの Transfer だけでブリッジ着金と決めず、base/arbitrum/optimism の公知 L2 ブリッジ宛ての取引だけを確定として数える。あわせて Arbitrum USDC のチェーン ID・トークンアドレス・オンチェーンの decimals・dexscreener の pool の向き（baseToken が対象）を照合し、異常価格を隔離し、Base の試運転プラス 2 件を同じ receipt で再計算する。

## まねる相手（根拠）
notes/judge/latest.md の「DeepSeek への指示」1（ds_scout_bridged_lag_l2）。u_earner_follow は copyable 0 人なので新規の模倣 bot は作らず、この scout の取得と判定の精度だけを直す。

## 試運転の結果
```
{"errors_detail": ["dexscreener:arbitrum:native:no_pair", "dexscreener:base:native:no_pair", "dexscreener:optimism:native:no_pair"], "chains_ok": 3, "dropped_chains": {}, "blocks_scanned": 120, "mints_seen": 3, "bridge_confirmed": 0, "unknown_mint": 3, "decimals_mismatch": 0, "price_missing": 0, "gas_unpriced": 0, "isolated_abnormal": 0, "diagnostics": {"isolated": [], "unknown_mints": [{"chain": "base", "tx": "0x1453b0b11a9e38a4b77ee8d44069aa6b018d37d7f14dd089c2aaaaaf469addf9", "to": "0x81d40f2

```

# ds_scout_bridged_lag_l2 の修正（2026-12-14、判定役の指示 1）

## 仮説
ゼロアドレスからの Transfer を全部ブリッジ着金と見なすと、通常のミント・decimals の取り違え・プールの向きの誤り・異常価格が利益に混ざる。送信先が公知の L2 ブリッジ（Base / Optimism の L2StandardBridge 0x4200000000000000000000000000000000000010、Arbitrum の L2ERC20Gateway 0x09e9222e96e7b4ae2a407b98d48e046088f6c05e・L2GatewayRouter 0x5288c571fd7ad117bea99bf60fe0841dc4e1a6a7）で、チェーン ID・トークンの decimals（オンチェーン）・dexscreener の baseToken が対象トークンであることを確かめ、ペッグから 20% 超の価格を隔離すれば、残るのは実測できる小さなずれだけになる。

## 測定方法
- 中継 research レーンで arbitrum / base / optimism の直近 40 ブロックを 10 ブロックずつ eth_getLogs（topics: Transfer, from=0x0、address は対象の USDC / USDC.e のみ）。範囲制限（range）だけ 1 ブロックに縮めて再試行し、api_key / unsupported は理由を残して止める。
- 各ミントについて eth_getTransactionByHash の to がブリッジ一覧にあるか、eth_call decimals() が期待値（6）と一致するかを確認。
- 価格は api.dexscreener.com の /latest/dex/tokens/<token> を chainId と baseToken.address で絞り、流動性 5,000 ドル以上の最も深い池だけを使う（プールの向きを一致させる）。
- 利益＝（1.0 − DEX 価格）× 数量 − 実測ガス（gasUsed × effectiveGasPrice × ネイティブ価格）。ペッグ超の DEX 価格は 0 とし、負けは数えない。
- Base の試運転プラス 2 件（0x1d7fe2c2…、0xcdeaf84b…）を同じ receipt で再計算し recheck に出す。

## 期待（結論の見込み）
- 修正前：bridge_confirmed 0・unknown_mint 40（Base の試運転プラス 2 件はどちらも to がブリッジではない）。
- 修正後：unknown_mint は利益に数えられず、bridge_confirmed のミントだけが opportunities に入る。recheck の 2 件は bridge=None として net が 0 前後になるか、ずれがあっても数えられない。
- 実測のずれが残るなら、earners に「ブリッジ確定＋プラス」の相手が出る。

## 前後で比べる指標
- bridge_confirmed（修正前 0）と unknown_mint の比
- opportunities・est_net_usd・positive（修正前は試運転の +2 件が根拠）
- recheck の 2 件の net_usd（修正前プラス 2 件 → 修正後）
- decimals_mismatch・isolated_abnormal・price_missing・gas_unpriced
- dropped_chains（取得できないチェーンと理由）

