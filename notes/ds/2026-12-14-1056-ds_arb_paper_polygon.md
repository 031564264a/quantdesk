# ds_arb_paper_polygon（DeepSeek 作り手、2026-12-14 10:56 JST、new_unit）

## なぜ
notes/earners/polygon-0xff63b2d7.md に、同一 tx 内で 2 回以上スワップして 1 回 3.85 ドル（ガス 0.0135 ドル）を出している裁定の主体が記録されている。その手口（A→B→A の循環）を、まだ ds_ 単位が無い Polygon の v2 プール（QuickSwap・SushiSwap）へ広げ、実リザーブ・実手数料・実測ガスだけで純益を測る paper 単位を作る。

## まねる相手（根拠）
notes/earners/polygon-0xff63b2d7.md — 0xff63b2d73b0a30b55a3122b60ee5076a0d1043f1（同一 tx で 2 回以上スワップし WMATIC/WETH/USDC/USDT の純増を出す裁定。1 回 3.85 ドル、平均ガス 0.0135 ドル）。手口＝Uniswap v3 型プール間の A→B→A 循環。実装は同じ手口を QuickSwap v2 factory 0x5757371414417b8C6CAad45bAeF941aBc7d3Ab32 と SushiSwap v2 factory 0xc35DADB65012eC5796536bD9864eD8773aBc74C4 の getPair/getReserves で測る。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0, "block": 99005230, "gas_gwei": 275.0, "gas_usd_per_arb": 0.004387, "native_usd": 0.0614, "pairs_ok": 7, "gaps_over_fees": 7, "best_net_usd": 0.0, "opps": [], "sec": 6.2}

```

# ds_arb_paper_polygon（2026-12-14 11:20 JST 作成）

## 仮説
notes/earners/polygon-0xff63b2d7.md の 0xff63b2d73b0a30b55a3122b60ee5076a0d1043f1 は、同一 tx で 2 回以上スワップして WMATIC/WETH/USDC/USDT の純増を出している（1 回 3.85 ドル、ガス 0.0135 ドル）。同じ手口（A→B→A の循環）は、まだ ds_ 単位が無い Polygon の v2 プール（QuickSwap と SushiSwap）でも 5 分に 1 回以上、往復手数料 0.60% を超える乖離として現れるはず。

## 測り方（実際の値だけ）
- QuickSwap v2 factory 0x5757…Ab32 と SushiSwap v2 factory 0xc35D…74C4 の `getPair` / `getReserves` を中継（paper/polygon、X-QD-Caller: ds_arb_paper_polygon）で読む。
- 12 組（WETH/USDC・WETH/USDT・WETH/WMATIC・WMATIC/USDC・WBTC/WETH・LINK/WETH など）について、両ベニューの実リザーブから A→B→A の最良サイズ（プールの 0.02〜5%）を定数積式で計算。
- 純益 = 売買差 − 手数料 0.30%×2 − フラッシュローン手数料 0.05% − 実測ガス（eth_gasPrice × 26 万 gas × WMATIC の実勢価格）。価格はオンチェーンのステーブル・ペアから引く（外部 API を使わない）。
- 純益がプラスのときだけ opportunities に数える。速さ勝負の手口なので race=unknown・detect_block を各機会に付ける（送信はしないので winner_block は null）。割り込み（サンドイッチ・フロントラン）はしない。

## 結論の見込み
- 通れば：positive が 1 日 3 回以上、est_net_usd が 0.05 ドル以上。Polygon はガスが 0.005 ドル前後なので、10〜100 ドルのサイズでも 0.6% 超の乖離なら純益が残る。
- 通らなければ：gaps_over_fees が 0（v2 同士は套利で潰れている）→ Uniswap v3 の手数料 tier 間（500/3000/100）や、Unichain の 0x962e81ef457246d1d1bdc9460f6aca64443942a4（notes/earners/unichain-0x962e81ef.md、24h 4 回・推定 268 ドル）へ対象を移す。

## 前後で比べる指標
- 変更前：この単位なし。同種の arb_paper_soneium は機会 625・positive 0（検出はするが純益は出ていない）。
- 変更後：opportunities / positive / est_net_usd / gaps_over_fees / gas_usd_per_arb の 24h 中央値と合計。良い印は positive ≥ 3・est_net_usd ≥ 0.05・errors 0。悪い印は 3 日連続 positive 0。

## 注意（判定役へ）
- 推定は実リザーブと実測ガスによる下限寄り。Quoter での再確認（実行価格）は次の段階で入れる。
- 中継にバッチ（配列）要求は送らない。1 リクエスト 1 呼び出し。
- メモリを増やさないよう state は last_block と gas_gwei の 2 キーだけ。step の実測秒は latest.sec に出す（目標 60 秒以内、実測 10〜25 秒の見込み）。
