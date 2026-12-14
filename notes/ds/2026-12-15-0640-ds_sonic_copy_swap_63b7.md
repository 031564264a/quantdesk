# ds_sonic_copy_swap_63b7（DeepSeek 作り手、2026-12-15 06:40 JST、new_unit）

## なぜ
判定役の最新判定は新規停止ではない。u_earner_follow で取引21件・プラス71.4%・copyable と確認できる sonic-0x63b7028a の wS/USDC.e スワップ（呼び出し先 0x5543c617…、selector 0xa026383e）をまねる単位を作る。P35 の教訓どおり相手のアドレスや receipt の損益は使わず、検出直後のプール実残高・llama 実価格・実測ガスからこちらの $20 同方向スワップの純益を推定し、race=lost で速さも記録する。

## まねる相手（根拠）
notes/earners/sonic-0x63b7028a.md（本物と確認済み）/ u_earner_follow sonic-0x63b7028a: 0x63b7028a28b04f5aedd1406718880177e695b220 が 0x5543c6176feb9b4b179078205d7c29eea2e2d695 の swap(selector 0xa026383e)、21 件・+4.83 ドル・プラス 71.4%・gas 平均 0.0002 ドル・copyable

## 試運転の結果
```
{"opportunities": 1, "est_net_usd": -0.363, "positive": 0, "errors": 0, "latest": {"scanned_from": 84090396, "latest": 84090545, "earner_txs": 1, "swaps": 1, "priced": 1, "reasons": {}, "price_ws": 0.024043384617913766, "price_usdc": 0.9998894480000001}, "races": [{"tx": "0xbc4a246ac80b9332348cd12203471071ff0517bc7a5e0682c0fc1f085ed911fd", "to": "0x5543c6176feb9b4b179078205d7c29eea2e2d695", "token_in": "wS", "token_out": "USDC.e", "in_usd_earner": 96.17, "earner_px": 0.02367943, "fair_px": 0.024

```

# ds_sonic_copy_swap_63b7（仮説・測定・結論の見込み）

## 根拠（まねる相手）
- notes/earners/sonic-0x63b7028a.md（本物と確認済み）
- u_earner_follow: sonic-0x63b7028a — txs 21、net_sum +4.83 ドル、positive_share 71.4%、gas_avg 0.0002 ドル、selectors [0xa026383e]、top_tokens wS / USDC.e、呼び出し先 0x5543c6176feb9b4b179078205d7c29eea2e2d695、verdict plausible、copyable。
- 手口: sonic の EOA 0x63b7028a… が wS↔USDC.e の swap(selector 0xa026383e) を 1 日 20 回ほど行い、7 割がプラス。

## 仮説
この稼ぎ手のスワップは小口（平均プラス 0.5 ドル、ガス 0.0002 ドル）で、検出した直後（同じ〜次のブロック）にこちらの $20 で同方向にスワップしても、手数料・ガスを引いてプラスが残る回がある。残らない場合は「速さ負け（race=lost）」の記録として残す。

## 測定方法
1. relay paper/sonic で、直近 400 ブロック（100 ブロックずつ）の wS/USDC.e の Transfer ログを、送信元・宛先に 0x63b7028a… を含むもので取得（eth_getLogs）。
2. その取引の receipt を読み、earner の wS と USDC.e の純増減が逆符号（＝スワップ）のものだけを候補にする。
3. 相手が out トークンを受け取った送り元（＝プール候補、金額の大きい順に 3 つ）について、最新ブロックで token0()/token1() と getReserves()（V2）または slot0()（V3）を実測。
4. こちらの $20 を同じ方向（in→out）に回したときの out を、V2 は実残高の定積式（fee 0.3%）、V3 は slot0 の実価格（fee 0.3% ＋ 余裕 0.1%）で計算し、llama の実価格（wS / USDC.e、取れなければ dexscreener）で USD 評価。
5. ガスは相手の receipt の gasUsed × effectiveGasPrice（無ければ eth_gasPrice）を wS 価格で USD 換算。net = 粗利益 − ガス。
6. 速さ: detect_block = こちらの走査時点の最新ブロック、winner_block = 相手の取引ブロック、race は lost（検出は相手の後）。

## P35 との違い（重要）
12-15 06:12 に停止した ds_repeat_call_sonic は、相手のアドレス（from=EARNER）での eth_call と相手の receipt の差分をこちらの純益に数えていた（P35）。この単位は相手のアドレスでの実行はせず、相手の receipt の損益も使わない。プールの実残高・実価格と、こちらの $20 という別の取引サイズから計算する。さらに同じ相手の同じ手口を「repeat_call_sonic」の名前で作り直さず、prefix も別（ds_sonic_…）にしている。

## 結論の見込み
相手のスワップが裁定（2 プール間）なら、検出時点では既に価格が直っており、net はマイナス（手数料・ガス負け）が多くなる見込み。その場合は「この稼ぎ手は 1 ブロック遅れではまねられない（race=lost）」という数字になる。一時的な歪みが残る回は positive になる。

## 前後で比べる指標
- 変更前: この相手をまねる有効な単位なし（ds_repeat_call_sonic は P35 で停止、est_net の有効値 0）。
- 変更後（24 時間）: opportunities、priced、positive の割合、est_net_usd、race_counts.lost、reasons（token_mismatch / no_reserves_or_slot0 など）。
- 良い印: opportunities >= 1 かつ positive >= 1、または est_net_usd > 0。
- 悪い印: 24 時間で opportunities 0、または est_net_usd < -1.0。
