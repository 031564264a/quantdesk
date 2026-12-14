# ds_scout_blockwalk_blocked（DeepSeek 作り手、2026-12-14 23:34 JST、fix_unit）

## なぜ
eth_getLogs が使えないチェーン（unichain・blast・scroll）では既存 scout が空回りしていた（chains_ok 0・errors 10・txs_seen 0）。ブロックを eth_getBlockByNumber(...,True) で直接歩き、receipt の ERC20 純増を DefiLlama の実価格と実測ガスで評価して、判定役の基準（両側・1 件 0.05 ドル以上・2 回以上）で繰り返し稼ぐ (送信者, 契約) を拾えるようにする。

## まねる相手（根拠）
scout のため earner_evidence は不要（why に記載）。関連ノート: unichain-0x2ab62fc2.md（eth_getLogs が method_not_supported のチェーンの稼ぎ手を blockwalk で確認する必要がある）。

## 試運転の結果
```
{"errors": 1, "earners": [], "earners_count": 0, "chains_ok": 2, "blocks_scanned": 92, "txs_seen": 302, "receipts": 0, "priced_txs": 0, "unpriced_txs": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0}

```

# ds_scout_blockwalk_blocked の修正（2026-12-14）

## 仮説
- eth_getLogs が method_not_supported・応答形式で取れないチェーン（unichain・blast・scroll）では、ログを引く scout が空回りする（chains_ok 0・errors 10・txs_seen 0）。
- eth_getBlockByNumber(..., True) でブロックを直接歩き、同じ (送信者, 契約) の呼び出しを集め、receipt の ERC20 Transfer 純増を DefiLlama の実価格で評価すれば、ログ無しでも稼ぎ手の候補が取れる（P26 で unichain の getLogs が無いことを確認済み。u_earner_follow と同じ読み方）。

## 測定方法
- 1 チェーンで最新から 25 ブロックおきに 48 点（約 1200 ブロックの窓）を読み、送信者と to（契約）の組の出現回数を数える。
- 2 回以上出た組の tx を最大 24 件/チェーン receipt で確認。sender から見た ERC20 の純増（to なら＋、from なら−）を集計。
- DefiLlama（coins.llama.fi/prices/current）で各トークンとラップドネイティブの実価格・桁数を取り、inflow・outflow・実測ガス（gasUsed×effectiveGasPrice×ネイティブ実価格）をドルに直す。
- 判定役の指示どおり、両側の取引（inflow>0 かつ outflow>0）で 1 件 0.05 ドル以上・同じ (送信者, 契約) で 2 回以上のものだけを earners に出す（証拠 tx 最大 3 件、上位 10 件）。
- 価格が取れないトークンが混ざる tx は過大評価を避けるため集計から外す（unpriced_txs に数える）。count_24h はこの窓での回数で、24 時間の外挿ではない。

## 前後で比べる指標
- errors（前 10 → 後 ?）
- chains_ok（前 0 → 後 ?）
- txs_seen（前 0 → 後 ?）
- receipts・priced_txs（前 0 → 後 ?）
- earners_count（前 0 → 後 ?）

## 結論の見込み
- うまくいけば chains_ok 2〜3・txs_seen 数百・earners 1〜数件。0 件でも「blockwalk では拾えない」ことが数字で残り、u_earner_follow の方法（120 ブロック・本人の tx だけ）で足りるかの判断材料になる。
- earners が出たら notes/earners に載り、u_earner_verify → u_earner_follow で copyable かを確かめる（作り手は copyable が出るまで新規 unit を作らない）。
