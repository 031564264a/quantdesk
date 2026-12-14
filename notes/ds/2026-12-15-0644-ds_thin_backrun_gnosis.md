# ds_thin_backrun_gnosis（DeepSeek 作り手、2026-12-15 06:44 JST、new_unit）

## なぜ
Gnosis には同一ブロックの同プール反対方向 Swap（thin-pool backrun）で 24 時間 +1.73 ドルの稼ぎ手 0xa37d3df3 が notes/earners に記録されているが、同型の実測単位は BSC にしかない。そこで BSC の ds_thin_backrun_bsc_measure と同じ型を Gnosis に広げ、実測残高と DefiLlama 実価格から最適バックランの純益と race（detect_block/winner_block）を測る。

## まねる相手（根拠）
notes/earners/gnosis-0xa37d3df3.md：address 0xa37d3df388dc4907f18f088b3d1786782ebf4a7d、呼び出し先 0x0f9d54d9ee044220a3925f9b97509811924fd269、手口 thin-pool backrun（同一ブロック内の同プール反対方向 Swap、24h 1回・+1.7312 USD・速さ勝負 yes）。notes/earners/bsc-0x29969301.md：address 0x2996930126840bdd0e89929d76e023dbc33fffa8、呼び出し先 0x1de460f363af910f51726def188f9004276bf4bc、PancakeSwap V2 系 thin-pool backrun（24h 4回・+88.8732 USD）。型は notes/sources/nomipoyo.md の試験中の thin-pool-backrun。

## 試運転の結果
```
{"errors": 0, "opportunities": 45, "est_net_usd": 3.009189, "positive": 45, "races": [{"tx": "0x36bb7280163eaff40b4f9d5c41dc411e276d5e4650ebbe8cdae2bc9b61543999", "pool": "0x0f9d54d9ee044220a3925f9b97509811924fd269", "block": 49791054, "detect_block": 49791106, "winner_block": 49791054, "race": "lost", "disloc_bps": 314.7, "best_input_usd": 107.0914, "gross_usd": 1.951645, "gas_usd": 0.0, "net_usd": 1.898099}, {"tx": "0xbe4d506608b185afbd6b940873913655e9b518210b279680c646eada10af21c9", "pool": "

```

# ds_thin_backrun_gnosis（2026-12-15）

## 仮説
- notes/earners/gnosis-0xa37d3df3.md：Gnosis の 0xa37d3df388dc4907f18f088b3d1786782ebf4a7d が 0x0f9d54d9ee044220a3925f9b97509811924fd269 を呼び、同一ブロック内の同プール反対方向 Swap で 24 時間に 1.73 ドル。
- BSC の 0x29969301…（+88.87 ドル）も同じ thin-pool backrun。型は notes/sources/nomipoyo.md の試験中の型。
- 仮説：Gnosis の薄い V2 プールで 50bps 以上の歪みが出るたびに、同じブロックの逆方向 Swap（先取り）が利益を上げている。こちらの paper 検知はブロック確定後なので、同じブロックに先取りがいれば race=lost、いなければ unknown になる。

## 測定方法
- 中継 paper/gnosis で直近ブロック（初回 60、以後 120 ブロックまで）の V2 Swap ログ（topic0 0xd78ad95f…）を取り、同一 (block, pool) で並べる。
- 各 Swap の直前残高：pool.getReserves() を block-1 で読み、同じブロックの Swap の in/out を順に当てて残高を再現。
- 実価格：DefiLlama coins（xdai:/gnosis:）。どちらかのトークンに価格が無ければ skipped_unpriced として数えない（ミームの偽利益を避ける）。
- 歪み = (r1/r0) / (p0/p1) − 1（bps）。50bps 以上で、定数積プールの逆方向取引を残高の 0.1〜50% で探索し、最大の粗益 − フラッシュローン 5bps − 実測ガス（180k gas × eth_gasPrice × xDAI 実価格）。
- 推定はすべて実測（残高・価格・ガス）。署名・送金・割り込みはしない。

## 結論の見込み
- 先取りが同ブロックにいる場合は race=lost が積み上がり、勝つには同一ブロックの先頭側で送る必要があると分かる。
- 歪みが 1 ブロックで戻るなら「先に出せていたか」の計測（lost の割合）で速度の必要性を判断できる。opportunities が 0 なら Gnosis は thin backrun の対象外。

## 前後で比べる指標
- 作成前：この単位なし（Gnosis の backrun 実測値は 0）。
- 作成後：opportunities / positive / est_net_usd / race_counts.lost / skipped_unpriced / elapsed_sec。
- 良い印：24 時間で opportunities >= 3・positive >= 1・est_net_usd > 0。悪い印：7 日で opportunities 0 または positive 0。
