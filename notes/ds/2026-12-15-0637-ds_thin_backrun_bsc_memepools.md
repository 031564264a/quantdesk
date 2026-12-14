# ds_thin_backrun_bsc_memepools（DeepSeek 作り手、2026-12-15 06:37 JST、new_unit）

## なぜ
本物と確認済みの BSC の thin-pool backrun 稼ぎ手（0x29969301・0x19454da6・0x98dbea0f・0x306cd1b6）が使う PancakeSwap V2 の薄いプール群を、同じ形（同一ブロックの Swap が作る価格の歪みを戻す反対売買）で測る単位です。既存の ds_thin_backrun_bsc_measure は 1 プール、ds_thin_backrun_bsc_multi は errors 3・swaps 0 だったので、7 トークン×WBNB/USDT の薄いプールに広げ、reserve を state で連続再生して eth_call を候補ごとに呼ばず、race=lost/unknown と detect_block/winner_block まで返します。

## まねる相手（根拠）
notes/earners/bsc-0x29969301.md（bsc 0x2996930126840bdd0e89929d76e023dbc33fffa8、呼び出し先 0x1de460f363af910f51726def188f9004276bf4bc、同一ブロックで同プールに反対方向の Swap＝thin-pool backrun）、notes/earners/bsc-0x19454da6.md（0x19454da65b0ccd577ba27bccdfbeff167cc427ea、呼び出し先 0x1de460f363af910f51726def188f9004276bf4bc）、notes/earners/bsc-0x98dbea0f.md（0x98dbea0f68c789d666b63114853ee1ca708e57da、呼び出し先 0x9689992f5b5c09447f15906d8d11214944488341）、notes/earners/bsc-0x306cd1b6.md（0x306cd1b67f53b3ec51dabe461c1b7c219a951a3c、プール/呼び出し先 0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc）

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "pools": 4, "block": 139370890, "last_block": 139370890, "logs": 1, "gas_usd": 0.00286, "bnb_usd": 439.96, "races": [], "race_counts": {"won": 0, "lost": 0, "unknown": 0}, "elapsed_sec": 2.29}

```

# ds_thin_backrun_bsc_memepools（2026-12-15 JST）

## 仮説
- 根拠：notes/earners/bsc-0x29969301.md（0x2996930126840bdd0e89929d76e023dbc33fffa8、呼び出し先 0x1de460f363af910f51726def188f9004276bf4bc）、bsc-0x19454da6.md（0x19454da65b0ccd577ba27bccdfbeff167cc427ea）、bsc-0x98dbea0f.md（0x98dbea0f68c789d666b63114853ee1ca708e57da）、bsc-0x306cd1b6.md（呼び出し先/プール 0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc）。いずれも PancakeSwap V2 系の薄いプールに同一ブロックで反対方向の Swap を出し、scout 推定で 1 回 19〜89 ドル、ガスは 0.003〜0.007 ドル。
- 仮説：同じ薄いプール群（7 トークン × WBNB/USDT）で、1% 以上の価格の歪みが起きれば、往復手数料 0.25%×2 と実測ガスを引いても 0.05 ドル以上の backrun 機会が定期的に残る。既存の ds_thin_backrun_bsc_measure は 1 プール、ds_thin_backrun_bsc_multi は errors 3・swaps 0 で棚卸しが進んでいない。

## 測定方法
- 初期化：PancakeSwap V2 factory の getPair で各トークン×WBNB/USDT のペアを引き、getReserves（block h-1）で quote 側の流動性が 1,500〜200,000 ドルの薄いプールだけ残す。BNB/USD は WBNB/USDT プールの reserve 比。
- 各回：eth_blockNumber、eth_gasPrice、BNB 価格（getReserves 1 回）、eth_getLogs（Swap topic、プール一覧でアドレス絞り込み、800 ブロック×最大 4 本）だけ。候補ごとの eth_call はしない。reserve は state に持ち、Swap ログ（amount0In/1In/0Out/1Out）を順に再生する。
- 歪み：そのブロックの最初の Swap 前の価格（ブロック開始価格）を基準に、各 Swap 後の価格比 −1。｜歪み｜≥1% で機会。
- 純益：歪みをブロック開始価格まで戻す逆方向取引を、V2 の式（9975/10000）で二分探索して求め、quote 単位の利益×quote の USD 価格 − ガス代（eth_gasPrice×130,000 gas×BNB/USD）。手数料は取引式に内包。
- race：同一ブロック内の後続 Swap が歪みを半分以下に戻せば race=lost（winner_block 記録）、無ければ unknown。won はこちらが送信しないので出ない。

## 結論の見込み
- 平常時は 1% の歪みが少なく機会 0 が続く見込み。急落・ミームの急な売りでは複数出る。
- 注意：基準価格を「ブロック開始価格」にしているため、前のブロックの歪みを次のブロックで戻す取引も機会として数え、同じ歪みを 2 回数える可能性がある（過大方向）。これは後で直す候補。

## 前後で比べる指標（数字）
- 前：ds_thin_backrun_bsc_measure runs 8・opportunities 3・est_net_usd 9.4265・positive 3・races 0。ds_thin_backrun_bsc_multi runs 1・opportunities 0・errors 3。
- 後：この単位の opportunities / est_net_usd / positive / errors、pools 数、race_counts（lost/unknown）、lost/(lost+unknown)。
- 比べ方：1 run あたりの opportunities と est_net_usd、同一ブロック勝者を観測できた割合。良ければ（opportunities ≥1/時、lost>0）薄いプールの棚卸しを他のトークンにも広げる。
