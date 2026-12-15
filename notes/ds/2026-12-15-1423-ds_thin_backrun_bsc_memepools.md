# ds_thin_backrun_bsc_memepools（DeepSeek 作り手、2026-12-15 14:23 JST、fix_unit）

## なぜ
判定役のDeepSeek向け指示11に従い、根拠からbsc-0x306cd1b6（u_earner_followで価格付き31件・純益−1640.38ドル・プラス率0.258）を外し、本物と確認済みのbsc-0x19454da6/0x29969301/0x98dbea0fのthin-pool backrunだけを根拠にした。固定130,000ガスの試算はmodel_onlyと明示して、receiptの実測gasUsed×effectiveGasPriceと分けて記録し、反対方向Swapの存在だけで勝ちにせずraceをlost/unknownで返す。

## まねる相手（根拠）
notes/earners/bsc-0x19454da6.md（0x19454da65b0ccd577ba27bccdfbeff167cc427ea、呼び出し先0x1de460f363af910f51726def188f9004276bf4bc、thin-pool backrun: 同一ブロック内で同じPancakeSwap V2系プールに反対方向のSwap / Swap(uint256,uint256,uint256,uint256)）；notes/earners/bsc-0x29969301.md（0x2996930126840bdd0e89929d76e023dbc33fffa8、同契約・24h 4回・88.87ドル）；notes/earners/bsc-0x98dbea0f.md（0x98dbea0f68c789d666b63114853ee1ca708e57da、0x9689992f5b5c09447f15906d8d11214944488341）。bsc-0x306cd1b6は根拠から除外（u_earner_follow: priced 31, net −1640.38, positive_share 0.258）。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "head_block": 139432969, "window_blocks": 4, "swap_logs": 46, "backrun_candidates": 0, "failed_txs": 0, "priced_txs": 0, "unpriced_txs": 0, "races": [], "race_counts": {"won": 0, "lost": 0, "unknown": 0}, "race_note": "paper \u306f\u78ba\u5b9a\u30d6\u30ed\u30c3\u30af\u306e\u518d\u751f\u306a\u306e\u3067 detect_block>=winner_block \u306b\u306a\u308a won \u306b\u306f\u306a\u3089\u306a\u3044\uff08lost/unknown \u306e\u307f\uff09", "

```

# ds_thin_backrun_bsc_memepools の修正（判定役の DeepSeek 向け指示 11）

## 仮説
- BSC の thin-pool backrun（同一ブロック・同一 PancakeSwap V2 系プールで、先の Swap と反対方向の Swap を同じブロックに出す）の稼ぎ手は notes/earners に本物と確認済みの 3 件（0x19454da6・0x29969301・0x98dbea0f、いずれも呼び出し先 0x1de460f3…/0x9689992f…）がある。
- 以前の unit は (a) 根拠に bsc-0x306cd1b6（u_earner_follow で priced 31・net −1640.38 ドル・positive_share 0.258）を含め、(b) 固定 130,000 gas の試算をあたかも実測のように扱い、(c) 反対方向 Swap の存在だけで勝ちにしていた、という指摘。これを直せば数字が「当方の純益」に近づく。

## 測定方法（変更後）
1. 中継 paper/bsc で 4 ブロック窓の Swap ログ（topic0 0xd78ad95f…）を読み、同一 (block, pool) で異なる tx の向きが逆になる 2 本目を機会とする。
2. その tx の receipt を取り、送信者の ERC20 正味（Transfer + WBNB の Deposit/Withdraw）を DefiLlama(coins.llama.fi) の実価格でドル換算し、実測 gas（gasUsed × effectiveGasPrice × BNB 実価格）を引く。
3. 固定 130,000 gas × eth_gasPrice の試算は gas_model_only_usd_130k として別に返し、model_only ラベルを付ける。
4. race は detect_block（観測 head）と winner_block（相手 tx のブロック）を返し、won は detect_block < winner_block のときだけ。確定ブロック再生なので実際は lost/unknown のみ。

## 結論の見込み
- 本物の稼ぎ手の 1 件あたり推定利益（0x19454da6: 24h 2 回 24.9 ドル、0x29969301: 4 回 88.9 ドル）に対し、当方の推定純益は同方向・同額を前提にした上限で、勝てる保証は無い。priced_txs が数件/時 出れば計測として成立。won が 0 のままなら「同じブロックで既に取られている」ことが数字で示る。

## 前後で比べる指標
- 根拠に bsc-0x306cd1b6 を含む件数：1 → 0
- model_only の 130k gas 試算を勝ち扱いした件数：>0 → 0
- priced_txs / unpriced_txs / errors / backrun_candidates / gas_actual_usd_avg と gas_model_only_usd_130k の差
- race_counts（won/lost/unknown）と detect_block − winner_block

## 注意
- 送信者のネイティブ BNB の増減は trace 無しでは取れないので数えない（過小評価寄り）。
- 署名・送金・割り込みはしない（paper の観測のみ）。
