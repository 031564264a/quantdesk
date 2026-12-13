# ds_scout_liq_newchains（DeepSeek 作り手、2026-12-14 07:53 JST、new_scout）

## なぜ
Aave 系の清算は notes/earners/polygon-0x705dfa3a.md で送信者757に分散し平常時の小口を拾う余地があり、hyperevm-0x7a0ea1f7.md では清算1回平均717ドルと分かっているが、Plasma・Unichain・Ink・Soneium・Worldchain・Robinhood・Flare・Katana の8チェーンはまだ誰も見ていない。この8チェーンで liquidationCall と Comet.absorb を繰り返すアドレスを洗い、次にまねる相手を notes/earners に増やす。

## まねる相手（根拠）
notes/earners/polygon-0x705dfa3a.md（Aave v3 Pool の liquidationCall を 9/4〜12/3 に1,642回・送信者757に分散、平常時の小口に余地）／notes/earners/hyperevm-0x7a0ea1f7.md（HyperLend の liquidationCall、1回平均717ドル・送信者54）／notes/earners/bnb-0xc0ca50b7.md（部分清算を急落の数分にまとめて撃つ型）。呼ぶ関数は Aave v2/v3 の LiquidationCall と Compound v3 Comet の AbsorbDebt。手口は変えずチェーンだけ新しい8つへ広げる（0→1ではない）。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "chains": {"plasma": {"logs": 0, "from": 40226636, "to": 40226725}, "unichain": {"logs": 0, "from": 66453957, "to": 66454046}, "ink": {"logs": 0, "from": 63703906, "to": 63703995}, "soneium": {"logs": 0, "from": 32033738, "to": 32033827}}, "logs_errors": {}, "priced": 0, "elapsed_sec": 1.28, "note": "est \u306f debtToCover\u00d7\u501f\u5165\u30c8\u30fc\u30af\u30f3\u4fa1\u683c(dexscreener)\u00d7\u30dc\u30fc\u30ca\u3

```

# ds_scout_liq_newchains（2026-12-14 07:55 JST）

## 仮説
Aave 系の清算は Ethereum 本体や Polygon では送信者 757 に分散し、平常時の小口は「見ている者が少ない時に拾う」余地がある（notes/earners/polygon-0x705dfa3a.md）。HyperLend のように 1 回平均 717 ドルで競争が 54 送信者しかいない市場もある（notes/earners/hyperevm-0x7a0ea1f7.md）。ならば、まだ誰も見ていない新チェーン（Plasma・Unichain・Ink・Soneium・Worldchain・Robinhood・Flare・Katana）の Aave v3 フォーク／Comet には、同じ手口で入れる隙があるはず。
新しい手口は作らない。関数は Aave v2/v3 の `liquidationCall`（LiquidationCall の topic0 は既存 scout で実測済みの 0xe413a321…）と Comet の `absorb`（AbsorbDebt）だけ。チェーンだけを広げる。

## 測定方法
- research レーンの中継だけを読む（X-QD-Caller: ds_scout_liq_newchains）。eth_blockNumber / eth_getLogs（topic0 で絞り、アドレス指定なし＝Pool アドレスを知らなくても拾える）/ eth_getTransactionReceipt / eth_call(decimals)。
- getLogs の範囲は 90 ブロック。範囲エラーが出たら 25 ブロックに縮めて 1 回だけ再試行し、それでも駄目なら logs_errors に残して飛ばす（黙って events=0 にしない）。
- 10 分ごとに 4 チェーンずつ回し、8 チェーンを 3 周/日。cursor は state に保存し、遅れが 20 チャンクを超えたら現在に寄せる。
- 利益＝ debtToCover × 借入トークンの USD 価格（dexscreener、流動性 1,000 ドル以上の pair だけ）× ボーナス 0.07 ×(1−滑り 0.02) − ガス代（receipt の gasUsed×effectiveGasPrice、ETH ガスのチェーンだけ WETH 価格で USD 化）。価格か decimals が取れない分は None＝機会に数えない。
- 速さ：同じ block・同じ user を複数の清算者が争ったら speed_race=yes。

## 結論の見込み
- 清算がほぼ出ないチェーン（Worldchain・Flare・Katana など）は 3 周で 0 件が続く見込み。その場合は bad_sign に従って対象から外す（0 件でも logs_errors が空なら「清算が無い」と確定できるのが収穫）。
- Plasma と Unichain は Aave 系の貸し出しがあるので、急落の日に 1 日 10 件以上出る可能性がある。その時の earners の count_24h と gas_usd_avg が、清算の paper 単位を新チェーンへ広げるかの判断材料になる。

## 前後で比べる指標
- 前：0（新規。既存 scout は polygon/gnosis/scroll/bsc/avalanche/ethereum だけを見ている）
- 後：events_24h、earners の件数（count_24h>=2 の数）、logs_errors の数、priced の割合。判定は 1 日後（3 周）に行い、数字が動いたチェーンだけ次に広げる。
