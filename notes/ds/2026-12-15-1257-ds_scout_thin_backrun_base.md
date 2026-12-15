# ds_scout_thin_backrun_base（DeepSeek 作り手、2026-12-15 12:57 JST、new_scout）

## なぜ
Base には thin-pool バックラン専用の scout がまだ無く、notes/earners には同型で稼ぐ Ethereum の 0x0c8c5891… や BSC の 0x29969301… が記録されているため、その手口を Base の Swap ログで探す。試験中の型 thin-pool-backrun（notes/sources/nomipoyo.md）の手順どおり、同一ブロック・同一プールの逆方向 Swap を検出し、receipt の Transfer と DefiLlama 実価格・実測ガスで送信者の純益を推定する。

## まねる相手（根拠）
scout のため why に記載（調べるイベント: research/base の Swap V2 topic0 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822 と V3 topic0 0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67、および各候補 tx の receipt の Transfer）。型の出典は notes/sources/nomipoyo.md、同型の稼ぎ手は notes/earners/ethereum-0x0c8c5891.md・bsc-0x29969301.md・bsc-0x19454da6.md

## 試運転の結果
```
{"earners": [{"chain": "base", "address": "0xa912e20547e2b30fc6ffad1a71a013f068e5fee9", "contract": "0x6ff5693b99212da76ad316178a184ab56d299b43", "method": "thin-pool backrun: \u540c\u4e00\u30d6\u30ed\u30c3\u30af\u30fb\u540c\u4e00\u30d7\u30fc\u30eb\u3067\u6700\u521d\u306e Swap \u3068\u9006\u65b9\u5411\u306e Swap \u3092\u884c\u3046 tx \u306e\u9001\u4fe1\u8005\u306e\u30c8\u30fc\u30af\u30f3\u6b63\u5473 \u00d7 DefiLlama \u5b9f\u4fa1\u683c \u2212 \u9001\u4ed8\u30cd\u30a4\u30c6\u30a3\u30d6 \u2212 \u5b

```

# ds_scout_thin_backrun_base（new_scout, 2026-12-15）

## 仮説
- notes/sources/nomipoyo.md の thin-pool-backrun（試験中の型）は、薄いプールに大口が入った直後に同一ブロック〜数ブロックで逆方向に取る手口。notes/earners では ethereum-0x0c8c5891（+2026 USD/24h）・bsc-0x29969301（+88.87 USD/24h）・bsc-0x19454da6 が同じ型で稼いでいる。
- Base は Aerodrome・Uniswap V2/V3 の薄い memecoin プールが多く、専用の thin_backrun scout が無い（ds_scout_thin_backrun_* は arbitrum/optimism/ethereum/bsc/polygon/linea/zksync/sonic 等に存在し base は未作成）。同じ型の稼ぎ手が Base にも居ると仮定して探す。

## 測定方法
- research/base で直近 60 ブロック（約 2 分）の Swap ログ（V2 系 topic0 0xd78ad95f…、V3 topic0 0xc42079f9…）を 20 ブロックずつ取得（1 つの応答が大きくなりすぎないよう分割）。
- 同一 (block, pool) で logIndex 順に並べ、最初の Swap と逆方向の 2 本目以降の Swap を「バックラン候補 tx」とする（同一 tx 内と同一送信者の連続は除外しないが、tx は辞書で重複排除）。
- 候補 tx の receipt から、送信者（from）の ERC20 Transfer 正味増減を計算し、DefiLlama coins API の実価格 × decimals で評価し、− tx.value×ETH 実価格 −（gasUsed×effectiveGasPrice＋l1Fee）×ETH 実価格 を引いて 1 tx の純益を推定する。
- 送信者ごとに集計し、純益順に上位 10 件を earners に出す。count_window/est_profit_usd_window は実測、count_24h/est_profit_usd_24h は window_sec からの換算（別々に記録）。
- 価格が取れないトークンを含む tx は unpriced_txs に数え、priced_txs と分ける。earners は検証前の候補であり copyable とは書かない。
- 検出は同一ブロック内に限定（template の「同じブロックか数ブロック以内」のうち同じブロックのみ）。次回以降、数ブロック以内の戻りも足す余地はある。

## 結論の見込み
- うまくいけば earners に est_profit_usd_24h > 0 のアドレスが数件出て、u_earner_verify に渡せる。
- 出ない場合の切り分け: (a) swap_logs が 0 = 中継の範囲/提供元の問題、(b) candidate_txs 0 = 窓が短い/同一ブロック反対売買が少ない → 窓を 300 ブロックへ、(c) priced_txs が低い = 新規 memecoin の価格欠落 → ステーブル/WETH ペアに限定、を次回試す。

## 変更前後で比べる指標（notes/judge/latest.md の指摘に合わせる）
- 既存の薄いプール系 scout（ds_scout_thin_backrun_arbitrum 等）には base が無い。比較は swap_logs / candidate_txs / processed_txs / priced_txs / est_net_usd / positive / earners の est_profit_usd_24h > 0 件数。
- 3 runs 後に上の数字を記録し、good_sign（priced_txs >= 10 かつ earners 正が 1 件以上）を満たすか判定する。
- 注意: これは scout（探索）であり、当方の取引機会ではない。opportunities/est_net_usd は候補 tx の実測合計で、explored に探索数（swap_logs・candidate_txs・priced_txs 等）を分離してある。earners は検証前で copyable ではない。
