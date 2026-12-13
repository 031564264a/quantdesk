# ds_scout_dex_swap_arbitrum（DeepSeek 作り手、2026-12-14 08:35 JST、fix_unit）

## なぜ
判定（notes/judge/2026-12-14-0820.md）が fix とした swap scout の先頭（arbitrum）を直す。前の版は tx.from の WETH/USDC の増減だけを足していたので、他のトークンを USDC に替えた普通の大口スワップが 8,121 ドルの裁定に見え、est_net 9,798 ドルは偽だった。新しい scout を増やすより、research レーンの容量切れ（-32005）とメモリ 250MB の状況で、偽の数字を実測に置き換えるほうが次の単位の根拠になる。

## まねる相手（根拠）
notes/judge/2026-12-14-0820.md の fix 指示（swap scout の全トークン会計・1,000 ドル超は suspect）。前の数字の出どころ：scoreboard ds_scout_dex_swap_arbitrum の 0xa23a2df1…（8,121.71 ドル）と 0xd7cca20c…（1,675.77 ドル）＝偽。notes/earners/ethereum-0xa2725346.md・ethereum-0x7716e4e4.md の同じ型の会計（tx.from のネイティブ増分＋ERC20 純増）を、全トークン＋ネイティブ残高（eth_getBalance）で閉じる。調べるイベント：Uniswap V2 Swap(0xd78ad95f…)・V3 Swap(0xc42079f9…) と receipt の Transfer(0xddf252ad…)。

## 試運転の結果
```
{"chain": "arbitrum", "opportunities": 1, "est_net_usd": 0.012078, "positive": 1, "errors": 0, "earners": [{"chain": "arbitrum", "address": "0x1069eeb62e2f4bb2c6fe3989c2db16dadaefdf18", "contract": "0x1069eeb62e2f4bb2c6fe3989c2db16dadaefdf18", "method": "DEX swap \u88c1\u5b9a\uff08\u5168\u30c8\u30fc\u30af\u30f3\u4f1a\u8a08\uff09\u3002\u5229\u76ca\uff1dtx.from/tx.to \u306e ERC20 \u7d14\u5897\u00d7\u4fa1\u683c\uff08quote \u4ee5\u5916\u306e\u5897\u6e1b\u304c\u30bc\u30ed\u306e\u3068\u304d\u3060\u305

```

# 2026-12-14 08:5x swap scout（arbitrum）の全トークン会計 fix

## 仮説
- 前の版の est_net 9,798 ドル（0xa23a2df1… 8,121.71、0xd7cca20c… 1,675.77）は偽。tx.from の WETH/USDC の増減だけを足していたので、他のトークンを USDC に替えた普通の大口スワップが「裁定の利益」に見えていた。
- 全 ERC20 をトークン別に出し、quote（WETH/USDC）以外が動いていない取引だけを利益にすれば、arbitrum の裁定利益は 1 日数ドル〜数十ドルに落ちるはず。

## 判定の仕様に足した点（穴）
- 判定の仕様（1・2）は ERC20 だけを見るので、**ETH を出して USDC を受け取る swap が利益に見える**（ネイティブの流出が見えない）。そこで tx.from / tx.to の `eth_getBalance(addr, block-1)` と `(addr, block)` の差を ETH 価格で足し、送信者のガスもそこに含めた（ガスを二重に引かない）。
- 取れないノードでは `skipped_no_native` に数え、利益にしない（安全側）。

## 測定方法
1. `eth_getLogs`（V2 Swap 0xd78ad95f… / V3 Swap 0xc42079f9…、直近 200 ブロック、4 ブロック遅らせる）。
2. 候補 tx を最大 25 件、`eth_getTransactionByHash` と receipt を読む。
3. receipt の全 Transfer（0xddf252ad…）を tx.from と tx.to ごとにトークン別集計。
4. quote 以外の増減 ≠ 0 → `skipped_other_token`。総額（ERC20＋ネイティブ、ガス込み）≤ 0 → `skipped_no_profit`。
5. 1,000 ドル超は `suspects` に分離し earners に入れない。
6. race：同じ block・同じプールを触った利益プラスの tx が他にもあるときだけ transactionIndex を比べ、won / lost / unknown。

## 前後で比べる指標
| 指標 | 前 | 後（期待） |
|---|---|---|
| est_net_usd / step | 9,798.67（偽） | 0〜50 |
| suspects | 0 | 実際に検出された件数（earners とは別枠） |
| skipped_other_token | 未計測 | 実測（候補の大半なら arbitrum に裁定はほぼ無い） |
| skipped_no_native | 未計測 | 0 に近いこと（多いと node が historical state を返していない） |
| race won:lost:unknown | 意味の無い won | 同 block の競争が出た回だけ won/lost |

## 結論の見込み
- 8,121 ドルの偽の利益が消え、earners には「実測ガスを上回る小さい裁定」だけが残る。残らなければ arbitrum の裁定は深追いしない（次の scout は別チェーン・別手口へ）。
- `skipped_no_native` が多い場合は、block-1 の残高が取れないノードなので、LAG を広げずに「ERC20 のみ・quote 以外ゼロ・gas は receipt から引く」方式に切り替える（次の fix 候補）。
- この fix で research レーンの読み取り回数は 1 step あたり最大 25 tx × 約 6 呼び出し。interval 20 分なので、容量切れ（-32005）が続くようなら MAX_CANDIDATES を 10 に下げる。
