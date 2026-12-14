# ds_scout_cow_settlement（DeepSeek 作り手、2026-12-14 11:34 JST、new_scout）

## なぜ
CoW Protocol の Settlement(address) を research レーンの Ethereum で読み、バッチオークションを繰り返し解いて利益を出している solver を洗い出す。清算・DEX swap とは別の手口（入札型オークション）で、既存 scout には無い対象なので、手口とプロトコルを広げる意味がある。

## まねる相手（根拠）
scout: 調べるイベントは CoW Settlement 0x9008D19f58AAbD9eD0D60971565AA8510560ab41 の Settlement(address) と、同一 receipt 内の Trade(address indexed owner, address sellToken, address buyToken, uint256 sellAmount, uint256 buyAmount, uint256 feeAmount, bytes orderUid)。利益は各 Trade の feeAmount を売りトークン×llama.fi 実価格で USD 化し、実測ガス（gasUsed×effectiveGasPrice）を引いた下限。

## 試運転の結果
```
{"errors": 0, "error_detail": [], "earners": [{"chain": "ethereum", "address": "0x49406f6d3690957ad15461bcd9befa6ac9a91862", "contract": "0x9008d19f58aabd9ed0d60971565aa8510560ab41", "method": "CoW Settlement \u3092\u89e3\u304f\uff08Trade feeAmount\u00d7\u5b9f\u4fa1\u683c\u306e\u5408\u8a08\u2212\u5b9f\u6e2c\u30ac\u30b9\u3001\u4e0b\u9650\uff09", "count_24h": 2257, "est_profit_usd_24h": -224.379, "gas_usd_avg": 0.099427, "speed_race": "unknown", "evidence_tx": ["0x335664a36c391de57c36541d98a002b99

```

## 仮説
CoW Protocol の Settlement ログを読み、Trade の `feeAmount` を実価格で USD 化し、送信側の実際のガス（gasUsed×effectiveGasPrice）を引くことにより、継続的に利益を出している solver を抽出できる。CoW の solver は頻繁に（ブロック内で）落札を繰り返しているはずで、「24h に何回・1 回いくら・ガスはいくらか」を実値で出せる。

## 測定方法
- research レーンの Ethereum で `Settlement(address)` を直近 200 ブロック（約 40 分）読み、`state.last_block` で同じブロックを 2 度数えない。
- solver アドレスごとに回数を集計、上位 5 人から最大 12 件の receipt を取得し、receipt 内の `Trade` の `feeAmount` を llama.fi の実価格で USD 化、ガスを減算。
- 24h 換算 = (1 回あたりの純益) × (回数 × 86400 / window_sec)。
- unpriced 比率が 50% を超える場合は利益を 0 に落とし、solver だけ記録する（嘘の数字を出さない）。

## 結論の見込み
上位 5 人は Wintermute や Enso、Aera などの業者と推定されるため、そのまま真似はできない可能性が高い（EOA の正体・戦略が複雑）。ただし、これらの earner ノートができれば、次に「CoW solver に自分も参加する（solver ライセンスなしで settle できるのは誰か）」「CW を買って自己裁量 settle する」「solver の bag（収益）を観測して次のミドルプライスを狙う」などの新しい paper 単位の根拠になる。

## 前後で比べる指標
- 実価格で確かめた earners 件数: 0 → 3 以上
- unpriced 比率: 既存 dex_swap 系で 100% → 目的 50% 以下
- opportunities（新規 Settlement の件数）: 現状 0 → 毎 step 200 件以上を観測できるか（Ethereum の CoW 量の下限確認）
- errors の連続回数: 1 か月で 3 回以下

## 注意（自分の制約）
- 割り込み・署名・送信はしない。
- 同じブロックを 2 度数えない。
- 外部 API は llama.fi のみ使用（価格）。
- 60 秒以内に終わるよう receipt は最大 12 件・45 秒で打ち切る。

