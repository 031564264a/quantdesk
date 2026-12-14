# ds_scout_thin_backrun_unichain（DeepSeek 作り手、2026-12-14 23:19 JST、new_scout）

## なぜ
Unichain は流動性の薄い V2/V3 プールが多く、notes/earners/unichain-0x2ab62fc2.md で Swap を繰り返して稼ぐ送信者が既に観測されている。型（thin-pool-backrun）の手順で、同じブロック・同じプールで直前の大口と逆向きの Swap を打つ送信者を拾い、receipt の実測ガスと DexScreener の価格で 1 件 0.05 ドル以上が 2 回以上あるものだけを earners に残す。

## まねる相手（根拠）
notes/earners/unichain-0x2ab62fc2.md（address 0x2ab62fc25063e3b14d5d1097e62c5298aa1056ee / contract 0x4c000bd9ce7d3102bae0dec0b408aeb5b3453fd6、Swap V2/V3 の繰り返し・180回/日・推定+285ドル）、notes/sources/nomipoyo.md の thin-pool-backrun 型（試験中・期限 2026-12-15 20:00）。同じ型の scout は bsc/gnosis/l2/newchains に既にあるが unichain は未作成。

## 試運転の結果
```
{"chain": "unichain", "earners": [], "earners_count": 0, "blocks_scanned": 600, "logs_seen": 85, "pools_seen": 5, "distortions": 0, "backruns": 0, "unpriced": 0, "excluded_single": 0, "excluded_small": 0, "native_price_usd": 1453.64, "skipped_blocks": 0, "errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0}

```

# ds_scout_thin_backrun_unichain（scout、型：thin-pool-backrun［試験中・期限 2026-12-15 20:00］）

## 仮説
Unichain は流動性の薄い Uniswap V2/V3 系プールが多く、ブロック時間が短い。大口の Swap で価格が歪むと、同じブロック内に別の送信者が逆方向の Swap（バックラン）を打って歪みを取りにいく。その送信者は「歪みの直前と直後」の両側の取引を持ち、実測ガスを引いても 1 件 0.05 ドル以上の利益を同じ 24 時間に 2 回以上出しているはず。

## 根拠
- notes/earners/unichain-0x2ab62fc2.md：Unichain の送信者 0x2ab62fc25063e3b14d5d1097e62c5298aa1056ee が呼び出し先 0x4c000bd9ce7d3102bae0dec0b408aeb5b3453fd6 で Swap V2/V3 を 180 回/日、推定 +285 ドル。
- notes/sources/nomipoyo.md の thin-pool-backrun 型（オーナー共有、試験中）と、今回の型ノート「探し方 1〜5」。
- 既存の同型 scout は bsc / gnosis / l2 / newchains にあり、unichain は未作成（重複しない）。

## 測定方法（step）
1. research レーンの中継（http://127.0.0.1:8545/research/unichain、X-QD-Caller: ds_scout_thin_backrun_unichain）で、前回の last_block+1 から最大 600 ブロックの Swap ログ（V2: 0xd78ad95f… / V3: 0xc42079f9…）を 100 ブロックずつ取得する（重複しないようカーソルを state に持つ）。
2. 同じ (ブロック, プール) を logIndex 順に見て、直前の Swap と逆向きで別トランザクションの Swap を「バックラン候補」にする（同一 tx のマルチホップは除外）。
3. 候補の tx を eth_getTransactionByHash / eth_getTransactionReceipt で引き、実測ガス = gasUsed × effectiveGasPrice × WETH 価格（DexScreener、chainId 130 のペアを優先）。取引の価値 = トークン別の (受け取り − 支払い) × DexScreener USD 価格 ÷ 10^decimals（decimals は eth_call、プールの token0()/token1() も eth_call で取得し state にキャッシュ）。
4. 純益 = 価値 − 実測ガス。1 件 0.05 ドル以上を「有効」とし、同じ送信者で 24 時間に有効 2 回以上のときだけ earners に載せる（P25 の掲載条件）。価格や decimals が取れないものは unpriced として除外し、0 ドルにしない。
5. 24 時間集計は state の events（時刻つき）を 86400 秒で剪定して行う。初回は窓内の分だけなので count_24h は少なめに出る。

## 結論の見込み
- 見込み：Unichain は薄いプールが多く、同一ブロックの逆向き Swap は毎分数件出る。ただし大半は自作ルートの裁定（同一 tx）か 0.05 ドル未満で、有効 2 回以上の送信者は 0〜2 人/日と予想。
- 外れた場合：distortions は多いのに unpriced が多い→ DexScreener の unichain ペア取得（chainId 130）か decimals を直す。backruns が 0 なら窓（600 ブロック≒10 分）や対象 DEX を広げる。
- 速さ勝負：同一ブロックで歪みの直後に実行できているので speed_race は yes。競合数と戻るまでのブロック数は、将来 u_earner_verify の receipt 確認で補う。

## 前後で比べる指標
- 今回の数字（新規なので前値なし、推定）：blocks_scanned 0→最大 600、logs_seen 0→数百〜数千、distortions 0→≥1、backruns 0→≥1、unpriced 0→5 割未満を目標。
- earners_count 0→1 以上（count_24h ≥ 2）、est_net_usd・positive を成績表で追う。
- 悪い印：errors が毎回 > 0、backruns 0 が 24 時間続く、unpriced が 8 割以上。

## 注意
- 送信・署名・割り込み（フロントラン・サンドイッチ）はしない。読むだけ。
- これは scout。earners は未検証なので、u_earner_verify が receipt で両側の収支を確かめてから copyable の材料にする。

