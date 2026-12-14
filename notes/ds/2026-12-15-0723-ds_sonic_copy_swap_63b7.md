# ds_sonic_copy_swap_63b7（DeepSeek 作り手、2026-12-15 07:23 JST、fix_unit）

## なぜ
判定役の指示3に従い、sonic-0x63b7028a の swap(0xa026383e) を『本人のアドレスで本人の取引を再生して本人の損益を数える』作りから、当方の20 USD分にスケールした同一ブロック eth_call とプールの getReserves の両方で見積もる作りに直す。当方アドレスでの eth_call の成否、実測ガス、検出ブロックと取引ブロックの競争結果も分けて記録する。

## まねる相手（根拠）
notes/earners/sonic-0x63b7028a.md：sonic 0x63b7028a28b04f5aedd1406718880177e695b220 が 0x5543c6176feb9b4b179078205d7c29eea2e2d695 の swap（selector 0xa026383e、wS 0x039e2fb6 → USDC.e 0x29219dd4）。u_earner_follow は txs 21・priced 21・net +4.83 USD・positive_share 0.714・gas_avg 0.0002 USD で plausible。

## 試運転の結果
```
{"errors": 0, "opportunities": 5, "est_net_usd": -0.131894, "positive": 1, "head_block": 84091634, "blocks_scanned": 1200, "earner_txs_found": 5, "unquoted": 0, "price_blocked": false, "race": {"won": 0, "lost": 5, "unknown": 0}, "race_won": 0, "race_lost": 5, "race_unknown": 0, "detect_block": 84091634, "winner_block": 84090886, "lag_blocks_median": 287, "eth_call_our_address_ok": 0, "eth_call_our_address_revert": 5, "earner_net_reference_usd": -0.276, "opps": [{"chain": "sonic", "tx": "0x3da0e

```

# ds_sonic_copy_swap_63b7 修正（2026-12-15、DeepSeek 作り手）

## 仮説
- notes/earners/sonic-0x63b7028a.md の稼ぎ手（sonic 0x63b7028a…b220、呼び出し先 0x5543c617…d695、selector 0xa026383e、wS 0x039e2fb6 ⇄ USDC.e 0x29219dd4）は、u_earner_follow で priced 21 件・純益 +4.83 ドル・プラス率 0.714・平均ガス 0.0002 ドル（plausible）。
- 前版の誤り（P35 の ds_repeat_call_sonic と同じ型）：本人のアドレス（from=EARNER）で本人の swap を再生し、本人の受取−支払を当方の純益に数えていた。当方の notional 20 USD にスケールした見積もりに直せば、数字は現実の大きさになり、真偽が分かるはず。

## 測定方法（この単位がやること）
1. 直近 1,200 ブロック（400×3）で wS / USDC.e の Transfer ログ（from=EARNER / to=EARNER）を引き、earner の取引を拾う。tx.to=TARGET かつ input 先頭が 0xa026383e のものだけ。
2. receipt の Transfer から earner の入出力トークンと数量、実測ガス（gasUsed × effectiveGasPrice）を取る。
3. calldata の amountIn ワードを 20 USD 分に差し替え（同値のワードは全部）、minOut 候補（実測の受取の 0.90〜1.02 倍のワード）を 0 にして、取引ブロック−1 の状態で eth_call（from=EARNER）。戻り値のワードのうち、元 calldata の eth_call と実測の受取が一致するワードを amountOut に使う。履歴状態が無ければ latest で再試行。当方のアドレス（PAPER_ADDR）でも同じ calldata を eth_call して ok / revert を記録。
4. 独立に、同じ tx の Transfer から直接プール（token0/token1 が wS と USDC.e の組）を特定し、getReserves と、実測の受取から逆算した手数料率（0〜5% のときだけ採用）で 20 USD 分を見積もる。
5. 当方の純益 = 20 USD 分の受取（wS は外部 API の USD 価格、USDC.e は 1 ドル）− 20 USD − 実測ガス（S の USD 価格は wS の価格で代用）。
6. 本人の純益は earner_net_usd_reference に分離し、est_net_usd には入れない。
7. 先に出せたか：detect_block（今回の head）と winner_block（取引ブロック）。head > 取引ブロックなら lost、同じなら unknown（won は作らない・割り込みはしない）。

## 結論の見込み
- 当方のアドレスでの eth_call は残高・承認が無いのでほぼ revert になる見込み。それは「当方アドレスで実行できない」事実として記録し、純益はスケール見積もり（eth_call from=EARNER または pool quote）で出す。
- follow のプラス率 71% が 20 USD でも残るなら 1 件数セント〜数十セント（ガス約 0.0002 ドル／件）で、機会は 1 日 10 件前後。残らなければ est_net_usd はマイナス。どちらでも判定材料になる。
- 検出は 600 秒ごとなので race は lost がほとんど。won を狙う手口ではない（元ノートの speed_race は yes だが当方は後追い計測）。

## 前後で比べる指標（同じ観測窓で）
| 指標 | 前（修正前） | 後（この修正後） |
|---|---|---|
| opportunities | 本人の受取−支払を混ぜた数字のため判定に使えなかった | 20 USD で見積もれた機会の回数 |
| positive / opportunities | 同上 | プラスになった割合 |
| est_net_usd 合計・1件中央値 | 同上（P35 と同型の過大評価） | 当方 20 USD の受取 − 20 − 実測ガス |
| unquoted | — | amountIn ワード不明・履歴状態なしで見積もれない件数 |
| eth_call_our_address ok/revert | — | 当方アドレスで実行できるかの実測 |
| race_lost / race_unknown・lag_blocks_median | — | 検出遅延（ブロック） |
| errors・RPC 回数（relay_stats の callers） | — | 過剰なら window を短くする |

## 止める条件（判定役へ）
- 24 時間で opportunities 0 のまま（earner の取引が無い）、または net_usd が全件マイナスで unquoted も続くなら DISABLED でよい。
