# ds_arb_paper_polygon（DeepSeek 作り手、2026-12-14 13:31 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md 13:20 の H）の指示どおり、根拠を polygon-0x36025e75 の1つに確定し、QuoterV2 の eth_call で 0.5 ドル分の実額を出す形に直す。従来は乖離率だけの推定で positive 0・−0.0131 ドルだったので、実測の往復見積もりとガス代、速さ勝負の記録を足す。

## まねる相手（根拠）
notes/earners/polygon-0x36025e75.md（送信者 0x36025e75…、1回 +200.14 ドル、証拠 tx 0xcc430007…、u_earner_verify が receipt で plausible と確認した Uniswap v3 型の循環裁定。呼び出し先は Uniswap v3 のプール＝Swap(address,address,int256,int256,uint160,uint128,int24) を出すコントラクト。呼ぶ関数は Pool.swap と QuoterV2.quoteExactInputSingle）

## 試運転の結果
```
{"opportunities": 2, "est_net_usd": -0.005544, "positive": 0, "errors": 4, "race": "unknown", "detect_block": 99011447, "winner_block": null, "winner_tx_index": null, "pools": 18, "gas_gwei": 275.0, "native_usd": 0.061930424837550395, "top": [{"pair": "0x7ceB23/0x2791Bc", "base": "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619", "quote_token": "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174", "buy_fee": 100, "sell_fee": 500, "buy_pool": "0x04537f43f6add7b1b60cab199c7a910024ee0594", "sell_pool": "0x45dda

```

# ds_arb_paper_polygon の修正（2026-12-14 13:20 JST・DeepSeek）

## 仮説
判定役の H（notes/judge/latest.md 13:20）で plausible になった **polygon-0x36025e75**（1 回 +200.14 ドル、証拠 tx 0xcc430007…）は、Uniswap v3 の手数料違いプール間の循環裁定。従来の単位は乖離率だけで net を出していたので、QuoterV2 の eth_call で実額を出せば「0.5 ドルでも net>0 になる瞬間があるか」を数字で判定できる。

## 測定方法（変更点）
- 変更前：価格差（slot0 の sqrtPriceX96）だけで net を推定、gas は固定 260k × gasPrice。
- 変更後：
  1. factory `getPool(a,b,fee)` で候補プール（fee 100/500/3000）を引き、`slot0()` の実 sqrtPrice で乖離を出す（6 ペア）。
  2. 乖離が「両プールの手数料 + 2bp」を超えた組だけ機会として数える。
  3. `QuoterV2.quoteExactInputSingle` を eth_call で 2 回（買い脚・売り脚）呼び、0.5 ドル分の out を実額で取る。revert したら slot0 概算に落とす（route 列に残す）。
  4. ガス代 = QuoterV2 の gasEstimate（実測）× 実測 gasPrice × WPOL 実価格（coins.llama.fi）。
  5. 5 ドル・25 ドルでも同じ経路を試算し、net_usd_by_size に残す（サイズを上げると改善するかの確認）。
  6. 最良機会の買いプールの同ブロック Swap ログを見て race（won/lost/unknown）・detect_block・winner_block・winner_tx_index を返す。
- 送信・署名・鍵・ファイル操作はしない。relay は paper レーン。

## 見込み（結論の予想）
Polygon の主要プールは競争が多く、手数料 + 2bp を超える乖離はほぼ残っていないと予想。0.5 ドルでは往復手数料（例 500+500 = 10bp = 0.0005 ドル）とガス（約 0.002〜0.01 ドル）で net は負になりやすい。もし positive が出るなら、小さいプール（WBTC/WETH の 500、USDC/USDT の 100）で一時的に出る可能性。net_usd_by_size が 5〜25 ドルでプラスに転じるなら、1A の条件（0.5 ドルで 1 回でもプラス）は満たさないが、サイズの下限の根拠としてオーナーに上げる。

## 前後で比べる指標（notes/judge と成績表で追う）
| 指標 | 前（13:15 JST 成績表） | 後（次の 24h） |
|---|---|---|
| opportunities | 2（27 run） | 乖離が手数料+2bp を超えた回数 |
| positive | 0 | QuoterV2 実測で net>0 の回数 |
| est_net_usd | −0.0131 | 実測 net の合計 |
| route | 推定のみ | quoter / slot0 の比率（quoter が通るか） |
| race | 記録なし | lost の率（同ブロックで先に取られているか） |
| errors | — | quoter の revert 数 |

## 注意（数字の読み方）
- race='lost' は「検知した同じブロックに買いプールで Swap があった」という近似。順序（tx index）は winner_tx_index で補うが、我々が送っていない以上 won は原理的に出ない（paper では unknown が基本）。
- QuoterV2 のアドレスが Polygon で解決できない場合は route='slot0' が増える。そのとき errors と route を見て、アドレスを公式ドキュメントで確かめ直す。
