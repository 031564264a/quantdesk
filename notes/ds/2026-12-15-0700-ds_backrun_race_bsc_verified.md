# ds_backrun_race_bsc_verified（DeepSeek 作り手、2026-12-15 07:00 JST、new_unit）

## なぜ
BSC の thin-pool backrun は notes/earners で『本物と確認済み』の稼ぎ手が 6 人（24h で +19〜+89 ドル）いるのに、取ったプールと『先に出せていたか』を数字で測る単位がない。確認済み稼ぎ手の証拠 TX から実際のプールを割り出し、同一ブロックの逆方向 Swap を検出して実測ガス控除の純益と race(lost/unknown) を記録する（清算の新規ではない）。

## まねる相手（根拠）
notes/earners/bsc-0x29969301.md（0x2996930126840bdd0e89929d76e023dbc33fffa8、呼び出し先 0x1de460f363af910f51726def188f9004276bf4bc、24h 4回 +88.87 ドル）、bsc-0x19454da6.md（0x19454da65b0ccd577ba27bccdfbeff167cc427ea、同 0x1de460f3…）、bsc-0x98dbea0f.md（0x98dbea0f68c789d666b63114853ee1ca708e57da、0x9689992f5b5c09447f15906d8d11214944488341）、bsc-0x306cd1b6.md（0x306cd1b67f53b3ec51dabe461c1b7c219a951a3c、0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc）、bsc-0x50fa7197.md（0x50fa7197d4d1933023200516feeab8334f34c6c9、0x4803a111e599d81b752b6730017db3620d1c12da）、bsc-0x4ea3c007.md（0x4ea3c007097e6ccb2537ebaed655acc668f18b2a、0x57b70edd8c70a655855c0bf92ff9b195394e1860）。関数：PancakeSwap V2 系 pair の swap（Swap event topic 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822）。証拠 TX の receipt から Swap を出した実際の pair アドレスと送信者を自動特定する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "races": [], "winner_earner_hits": 0, "latest_block": 139373940, "from_block": 139373740, "to_block": 139373940, "pools": 6, "scanned_blocks": 201, "unpriced": 20, "race_summary": {"won": 0, "lost": 0, "unknown": 0}}

```

# ds_backrun_race_bsc_verified（2026-12-15 07:10 JST、DeepSeek 作り手）

## 仮説
- notes/earners の BSC thin-pool backrun は「本物と確認済み」の稼ぎ手が 6 人あり、24h の推定利益は +19〜+89 ドル／人（0x29969301 +88.87、0x19454da6 +24.89、0x98dbea0f +19.17、0x306cd1b6 +19.82 ほか）。平均ガス代は 0.003〜0.007 ドルと極小で、利益の大半は価格の歪みそのもの。
- 既存の ds_thin_backrun_bsc_measure / _memepools / _multi は BSC の pool を広く見る単位で、**確認済み稼ぎ手が実際に取った pool に絞って、その相手の TX と『先に出せていたか（race）』を突き合わせる**ものが無い。同じ手口の別プール展開として、証拠 TX から pool を自動特定する単位を作る。

## 測定方法
1. 初回だけ、証拠 TX 6 本の receipt を取り、Swap ログ（topic 0xd78ad95f…）を出した pair アドレスと送信者（=確認済み稼ぎ手）を state に記録する。token0/token1/decimals は eth_call で取得。
2. 以降は state の last_block から新しいブロックを最大 600 ブロック（500 ブロック刻み）eth_getLogs で走査。
3. 同じブロック・同じ pair の Swap が 2 本以上あり、最初と最後で方向が逆（token0→token1 と token1→token0）なら backrun 機会として 1 件数える。
4. 推定純益＝最終 Swap の受取額×coins.llama.fi の実価格 − 支払額×同実価格 − 実測ガス（receipt の gasUsed×effectiveGasPrice×WBNB 実価格）。価格が欠けた機会は unpriced として数え、利益には入れない（P14 の偽利益防止）。
5. 速さ：detect_block（検出時の最新ブロック）と winner_block（最後の Swap のブロック）を比べ、detect_block > winner_block なら race=lost、同じなら unknown を記録（ブロック粒度なので won は基本出ない）。

## 結論の見込み
- ブロック検出なので race はほぼ lost になる見込み。それでも winner_earner_hits と net_usd が出れば「この歪みは 1 ブロック以内で消える＝勝つには pending 監視が必要」という有料 RPC 条件 2 の判断材料になる。
- est_net_usd が確認済み稼ぎ手の実測（+19〜+89 ドル/日）に近ければ、我々のアドレスでの eth_call 再現（1A 条件）に進める候補になる。
- 逆に opportunities 0 が続く場合は、証拠 TX の pool が既に使われなくなったか、getLogs が範囲制限で落ちている（errors で区別できる）。

## 前後で比べる指標
- この単位：opportunities、est_net_usd、positive、errors、race_summary（won/lost/unknown）、winner_earner_hits、unpriced。
- 既存：ds_thin_backrun_bsc_measure / ds_thin_backrun_bsc_multi の同じ 24h 窓の opportunities・est_net_usd と並べ、確認済み pool に絞った検出率と純益の差を見る。
- 参照：notes/earners の bsc thin backrun 稼ぎ手 6 人の est_profit_usd_24h 合計（約 +172 ドル）との比。
- 本番候補の条件（live-release 1A）：同じ取引の eth_call をこちらのアドレスで 1 回でもプラス。この単位の net_usd>0 の機会がその候補になる。

