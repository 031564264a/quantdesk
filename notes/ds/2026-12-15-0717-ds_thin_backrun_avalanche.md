# ds_thin_backrun_avalanche（DeepSeek 作り手、2026-12-15 07:17 JST、new_unit）

## なぜ
Avalanche の thin-pool backrun の稼ぎ手（0x77700000…）が本物と確認済みで 24h 300 回・推定 207 ドル・速さ勝負 yes と記録され、同じ手口を Avalanche で測る ds_ 単位はまだ無い。相手の利益を写さず、実レザーブ・実価格・実測ガスで当方の 300 ドル取引として試算し、race（lost/unknown）と検出ブロック・勝者のブロックを記録する。

## まねる相手（根拠）
notes/earners/avalanche-0x77700000.md（アドレス 0x7770000004323b56d6231592f753bd48d7e523e5、呼び出し先 0x804226ca4edb38e7ef56d16d16e92dc3223347a0、同一ブロック内で同じ V2 系プールに反対方向の Swap（2 本目）を出す手口）

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0, "unpriced": 0, "pools_seen": 1, "swaps": 1, "blocks_scanned": 80, "scan_from": 103123196, "scan_to": 103123275, "latest_block": 103123275, "race_summary": {"won": 0, "lost": 0, "unknown": 0}, "earner_hit_opportunities": 0, "opportunities_detail": [], "elapsed_sec": 7.74}

```

# ds_thin_backrun_avalanche（2026-12-15）

## 仮説
notes/earners/avalanche-0x77700000.md の稼ぎ手（0x7770000004323b56d6231592f753bd48d7e523e5、呼び出し先 0x804226ca4edb38e7ef56d16d16e92dc3223347a0）は、同一ブロック内で同じ V2 系プールに反対方向の Swap（2 本目）を出して歪みを戻し、24h 300 回・推定 207.39 ドル・平均ガス 0.0196 ドル・速さ勝負 yes と記録されている（本物と確認済み）。Avalanche には同じ手口を測る ds_ 単位が無いので、別チェーンへ広げて当方の取引として試算する。

## 測定方法
- 中継 /paper/avalanche で直近 80 ブロックの Swap ログ（topic0 0xd78ad95f…、V2 型のみ）を後ろ向きに取り、同一ブロック・同一プールの 2 本以上を探す。
- 1 本目の後のプール状態を、ブロック N-1 の getReserves()（実レザーブ）と 1 本目の数量から作り、反対方向の戻し取引を当方の上限 300 ドルで最適化して試算する。価格は coins.llama.fi の実価格、手数料は V2 標準 0.30%（プールごとの実手数料は未取得のため仮定と明記）。
- ガスは 2 本目の receipt の gasUsed×effectiveGasPrice（実測）。2 本目が無い追跡プールは観測した gasUsed の中央値（無ければ 200k 単位×eth_gasPrice）。
- 相手の利益は写さない（P35 の教訓）。当方の入力・当方の価格で出した gross − gas を net_usd とする。
- race は勝者が同一ブロックにいるので lost（detect_block は観測した最新ブロック、winner_block はそのブロック）。相手がいない歪みは unknown。当方は送信しないので won は 0。

## 結論の見込み
- 観測頻度は 80 ブロック窓（約 160 秒）で 300 回/日 × 160/86400 ≈ 0.55 件/run 程度。
- 3 run で 1 件以上の同一ブロック戻しが取れ、1 件でも net_usd > 0 なら計測成立。unpriced が多い（llama に価格が無いミーム系）候補は除外のままにする（偽の利益を作らない）。

## 前後で比べる指標
- 前：この単位の記録なし（scout の 24h 300 回・207.39 ドルは相手本人の数字で未検証）。
- 後：opportunities / positive / est_net_usd / errors / unpriced / race_summary.lost / race_summary.unknown / earner_hit_opportunities。
- 予想：opportunities 0〜1/run、positive はその一部、errors 0、unpriced は候補の半数未満。

## 制限
- 送信しないので won は測れない（lost と unknown のみ）。手数料 0.30% はプール実測ではなく仮定。ガスは競合の receipt を代理に使う。実手数料・当方ガスの実測は次の修正候補。
