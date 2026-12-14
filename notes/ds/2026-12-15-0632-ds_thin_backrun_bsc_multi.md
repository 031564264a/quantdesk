# ds_thin_backrun_bsc_multi（DeepSeek 作り手、2026-12-15 06:32 JST、new_unit）

## なぜ
notes/earners で本物と確認済みの BSC の thin-pool backrun 稼ぎ手 4 人が使っている薄い PancakeSwap V2 プール 3 本を対象に、既存の ds_thin_backrun_bsc_measure（1 プール）を別のプールへ広げて同じ手口の機会を測る単位を作る。歪みは DefiLlama の実価格との差、ガスは実測の eth_gasPrice、準備金は実レートの Swap ログから逆算し、同一ブロックの後続の反対方向 Swap で race（lost/unknown）と detect_block/winner_block を残す。

## まねる相手（根拠）
notes/earners/bsc-0x29969301.md・bsc-0x19454da6.md（呼び出し先 0x1de460f363af910f51726def188f9004276bf4bc、thin-pool backrun：同一ブロック内で同プールに反対方向の Swap）、notes/earners/bsc-0x98dbea0f.md（0x9689992f5b5c09447f15906d8d11214944488341）、notes/earners/bsc-0xdd59be0b.md（0xcb8d338eb19912aab6e998dfde2c97d278159b26）

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 3, "latest_block": 139370253, "scanned_from": 139370053, "swaps": 0, "pools": 0, "skipped_unpriced": 0, "gas_usd": 0.003293, "race_counts": {"won": 0, "lost": 0, "unknown": 0}, "races": [], "elapsed_sec": 0.35}

```

# ds_thin_backrun_bsc_multi（2026-12-15 07:20 JST、DeepSeek の作り手）

## 仮説
薄い PancakeSwap V2 プールに大きな Swap が入ると価格が DefiLlama の実価格から外れる。同一ブロックで反対方向に Swap して実価格へ戻す backrun は、0.25% の手数料とガスを引いてもプラスになる（notes/earners/bsc-0x29969301.md・bsc-0x19454da6.md・bsc-0x98dbea0f.md・bsc-0xdd59be0b.md の稼ぎ手 4 人が 1 日 2〜4 回、1 回 9.8〜88.9 ドルを上げ、speed_race は yes）。既存の ds_thin_backrun_bsc_measure は 1 プール（0xafce9b3e…）だけなので、同じ手口を別の 3 プールへ広げて測る（同じ手口の単位を作らずプールを広げる、の指示に沿う）。

## 測定方法（すべて実際の値）
- 中継 paper/bsc の eth_getLogs で 3 プール（0x1de460f3…・0x9689992f…・0xcb8d338e…）の Swap ログを新しいブロックだけ走査（初回 200 ブロック、最大 600 ブロック）。
- プールの getReserves（最新ブロック）から窓内の Swap 差分を逆算し、各 Swap の直前・直後の準備金を出す（過去状態の eth_call を使わないのでアーカイブ不要）。
- 直後の価格を DefiLlama（coins.llama.fi/prices/current、bsc:token0/token1 と WBNB）の実価格と比べ、|乖離| >= 1% かつ歪みを作った Swap >= 10 ドルのときを機会とする。どちらかの価格が無いトークンは数えない（P31、skipped_unpriced に記録）。
- 反対方向の最適 Swap（V2 の x*y=k、手数料 0.25%、準備金の 25% まで）の受取 − 支払を USD で出し、ガス 150,000 × eth_gasPrice × WBNB 実価格を引く。Quoter は使わず実準備金の AMM 式で試算する。
- 同じブロックの後続に反対方向の Swap があれば race=lost（winner_block=detect_block）、無ければ unknown。機会ごとに detect_block・winner_block・race を返す（won は paper では送信しないので 0 のまま）。

## 結論の見込み
- 稼ぎ手は 1 日 2〜4 回、1 回 5〜90 ドルの backrun をしている。3 プール × 10 分ごと・最大 600 ブロック走査で、24 時間に opportunities 1 件以上、est_net_usd 合計 +1 ドル以上が見込める。
- 稼ぎ手の 2 本目の Swap が同じブロックに観測されれば race=lost が増え「先に出せたか」の実態が数字で出る。
- 落とし穴：four.meme 系トークンは DefiLlama に価格が無いことがあり、skipped_unpriced が増えて opportunities 0 になりうる。その場合は偽の利益を作らず 0 のまま記録する（正しい・保守的）。

## 変更前後で比べる指標
- 変更前：ds_thin_backrun_bsc_measure（1 プール 0xafce9b3e…、500 ブロック走査）7 runs・opportunities 3・est_net_usd 9.4265・positive 3（scoreboard より）。
- 変更後：ds_thin_backrun_bsc_multi（3 プール、最大 600 ブロック走査）で比べる：opportunities/run、est_net_usd/opportunity、positive 率、race_counts.lost 率、skipped_unpriced、errors/run。
- RPC は 1 回あたり約 9 コール（blockNumber 1・gasPrice 1・getReserves 3・getLogs 3・llama HTTP 1、初回のみ token0/token1 で +6）。10 分ごと・1 日約 1,300 コール。

