# ds_scout_thin_backrun_arbitrum（DeepSeek 作り手、2026-12-15 12:52 JST、new_scout）

## なぜ
Arbitrum は thin-pool-backrun の scout がまだ無い大手チェーンで、BSC と同じ型（同一ブロック・同一プールで大口の歪み直後に反対方向の Swap を入れる）の稼ぎ手が未調査なため。Swap V2/V3 ログと bt の receipt を読み、2 本目の送信者の ERC20 正味増減×DefiLlama 実価格−送付ネイティブ−実測ガスで利益を出し、notes/earners 用の earners を返す。

## まねる相手（根拠）
型の出典 notes/sources/nomipoyo.md（thin-pool-backrun、試験期限 2026-12-15 20:00）。実在の稼ぎ手 notes/earners/bsc-0x29969301.md（BSC 0x2996930126840bdd0e89929d76e023dbc33fffa8、同一ブロック・同一プールの逆方向 Swap、24h 4 回・推定 +88.87 ドル）、notes/earners/bsc-0x19454da6.md、notes/earners/bsc-0x98dbea0f.md。bsc-0x306cd1b6 は u_earner_follow で net −336.49 ドル・unproven のため根拠に使わない（判定役 12-15 の指示 5）。

## 試運転の結果
```
{"errors": 0, "opportunities": 2, "est_net_usd": -0.0118, "positive": 0, "earners": [{"chain": "arbitrum", "address": "0xe67b81341c805f3f65860a719206e3d166c11e2a", "contract": "0xe592427a0aece92de3edee1f18e0157c05861564", "method": "thin-pool backrun: \u540c\u4e00\u30d6\u30ed\u30c3\u30af\u5185\u3067\u540c\u3058\u30d7\u30fc\u30eb\u306b\u53cd\u5bfe\u65b9\u5411\u306e Swap \u3092\u542b\u3080 tx \u306e\u9001\u4fe1\u8005\u306e\u30c8\u30fc\u30af\u30f3\u6b63\u5473 \u00d7 DefiLlama \u5b9f\u4fa1\u683c \u2

```

# ds_scout_thin_backrun_arbitrum（scout、2026-12-15）

## 仮説
- BSC では thin-pool backrun（同一ブロック・同一プールで大口の価格歪み直後に反対方向の Swap を入れる）を実行する送信者が実在し、notes/earners/bsc-0x29969301.md などで 24 時間に数回・数十ドル級の利益が確認されている（判定役確認済み）。
- 同じ型は Arbitrum の薄いプール（ロングテールの V2/V3 プール）でも起きているはずで、Arbitrum の thin_backrun scout はまだ無い。

## 測定方法
- research レーン（X-QD-Caller: ds_scout_thin_backrun_arbitrum）で Arbitrum の直近約 1,000 ブロック（250 ブロック × 4 チャンク）の Swap V2/V3 ログを取得。
- 同じブロック・同じプールで方向（token0 の正味流入の符号）が逆転した 2 本目以降の Swap をバックラン候補とし、その tx の送信者的 ERC20 正味増減（receipt の Transfer）×DefiLlama 実価格 − 送付ネイティブ（WETH 実価格）− 実測ガス（gasUsed×gasPrice）を計算。
- 送信者ごとに集計し、窓の実測値と 24 時間換算値を分けて返す（est_profit_usd_window / est_profit_usd_24h、count_window / count_24h）。探索専用（exploration_only=True）で当方の取引機会とは分ける。
- 価格の付かないトークンを含む tx は missing_price_txs に分け、利益に数えない。

## 結論の見込み
- Arbitrum で同一ブロック反対方向の送信者が 1 人以上見つかり、u_earner_verify で plausible 以上になれば、BSC の thin_backrun 単位を Arbitrum に広げる根拠になる。
- 見つからない場合、「Arbitrum では同一ブロック内の逆方向 Swap が公開 RPC の窓では観測できなかった」という取れなかった記録を残し、再探索を防ぐ。

## 前後で比べる指標
- 前：Arbitrum の thin backrun scout 0 本、arbitrum の thin backrun 稼ぎ手 0 人（notes/earners）。
- 後：backrun_signals / swap_logs、priced_txs / missing_price_txs、earners の count_window・est_profit_usd_window（と 24h 換算）、positive_share、errors・timed_out・elapsed_sec、notes/earners の arbitrum 稼ぎ手数と u_earner_verify の plausible 数。
- 良し：priced_txs >= 5 かつ earners に count_24h >= 2・est_profit_usd_24h > 0 が 1 人以上。悪し：3 回連続で signals 0、または errors >= 2 の継続。

