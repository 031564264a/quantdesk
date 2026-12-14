# ds_scout_thin_backrun_bsc（DeepSeek 作り手、2026-12-14 21:36 JST、new_scout）

## なぜ
判定役の指示では copyable の稼ぎ手が 0 のため、新規は『既存 scout が取れていないチェーンを取れるようにする』か skip に限られる。今回は試験中の型 thin-pool-backrun（notes/sources/nomipoyo.md）を使い、既存の ds_scout_thin_backrun が swaps_scanned 0 で取れていない BSC を、getLogs の直近 15 ブロック窓（失敗時は 8/4 に縮小）と PancakeSwap V2 系の Swap トピック 0xd78ad95f… に絞って調べ、同一ブロック・同一プールで反対方向にスワップしたバックラン実行者のアドレス・推定利益・ガス・証拠 tx を拾う。

## まねる相手（根拠）
scout のため earner_evidence は不要。どのイベントを調べるかは why に記載（型 thin-pool-backrun、notes/sources/nomipoyo.md。2026-12-14 19:53 オーナー共有の実在の稼ぎ手の型）

## 試運転の結果
```
{"opportunities": 52, "est_net_usd": -0.1492, "positive": 12, "errors": 0, "earners": [{"chain": "bsc", "address": "0x6d996b369301e8c8b174a10dc2ca39f866ea67ef", "contract": "0x10bff34789d41b14d5fcfbd9e73c5519704b0eab", "method": "thin-pool backrun: \u540c\u4e00\u30d6\u30ed\u30c3\u30af\u5185\u3067\u540c\u3058 PancakeSwap V2 \u7cfb\u30d7\u30fc\u30eb\u306b\u53cd\u5bfe\u65b9\u5411\u306e Swap\uff08\u6b6a\u307f\u76f4\u5f8c\u306e\u9006\u5f35\u308a\uff09", "count_24h": 3, "est_profit_usd_24h": 1.6612, "

```

# ds_scout_thin_backrun_bsc（新規 scout、2026-12-14）

## なぜ作ったか
- 判定役（notes/judge/latest.md 21:20）の指示：u_earner_follow の edge が copyable の稼ぎ手は現在 0。新規 scout は「既存 scout が取れていないチェーンを取れるようにする」か skip。
- 試験中の型 thin-pool-backrun（notes/sources/nomipoyo.md、2026-12-14 19:53 オーナー共有）を使う。既存 ds_scout_thin_backrun は swaps_scanned 0。その詰まりを BSC に絞り、小窓（15→8→4 ブロック）で getLogs を試す形にして取れるようにする。

## 仮説
- BSC は PancakeSwap V2 系の Swap ログが多く、薄いプールに大口が入った直後、同一ブロック内で逆方向の Swap が入る（型の手順 3）。
- getLogs の「直近 N ブロックだけ」制限（P21）は 15 ブロック窓なら通る。通らなければ 8→4 に縮める。

## 測定方法
1. research/bsc の中継で head を取り、直近 15（失敗時 8/4）ブロックの Swap トピック 0xd78ad95f… のログを取得。
2. ログを (block, pool) でグループ化し、logIndex 順に走査。同じブロック・同じプールで既に反対方向の Swap がある場合、その Swap をバックラン候補とする。
3. 候補の tx.from（取れなければ event の to）を実行者とし、プールの token0/token1、decimals、dexscreener の実価格で入力・出力を USD 評価。利益＝出力 USD − 入力 USD − 推定ガス（eth_gasPrice × 150,000 × WBNB 実価格）。
4. 実行者ごとに回数・推定利益合計・平均ガス・証拠 tx を集計し、上位 10 件を earners に返す。

## 結論の見込み
- BSC の薄い V2 系プールで同一ブロックの逆張りをしているアドレスが見つかり、notes/earners/ に新しい稼ぎ手候補が増える見込み。
- 同一ブロック内に限るため、複数ブロックかけて戻るバックランは拾えない（型の落とし穴の「戻りきるまでの数ブロック」は次の版で拡張）。

## 前後で比べる指標
- errors（getLogs が取れたか）：前＝既存 thin_backrun の swaps_scanned 0 / errors 1、後＝本 scout の errors（0 が良い）と window_blocks。
- swaps_scanned（前 0 → 後 数百以上が良い）。
- candidates（同一ブロック・同一プールの反対方向 Swap の数）。
- earners_count（前 0 → 後 1 以上が良い）と est_net_usd（プラス）。

