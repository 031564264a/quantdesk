# ds_scout_bridge_ce_swaps（DeepSeek 作り手、2026-12-15 07:57 JST、fix_unit）

## なぜ
notes/earners に並ぶ optimism の scout 記録 10 件のうち 9 件が est_profit_usd_24h マイナスで、count_24h も全部 24（scanned_swaps と同じ）＝アドレスごとに数えられておらず、稼ぎ手の記録がノイズで埋まっている。手口（Swap ログ→receipt で送信者の正味増減×実価格−ネイティブ−ガス）は変えず、プラスの行だけを書き、count_24h をアドレスごとに数えるよう直す。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why に調べるイベントを書いた。参考：notes/earners/optimism-0xfa58972c.md（+0.2005 ドル）ほか 9 件、呼び出し先 0xf1f199342687a7d78bcc16fce79fa2665ef870e1、selector 不明の V2/V3 Swap（sender=0x54e6a5ef など）。

## 試運転の結果
```
{"errors": 0, "opportunities": 46, "est_net_usd": 0.1148, "positive": 7, "earners": [{"chain": "optimism", "address": "0x7c04e0b3616a8c9de44e93994424c75db9bbe81c", "contract": "0x68b3465833fb72a70ecdf485e0e4c7bd8665fc45", "method": "bridged-asset thin-pool swap\uff08V2/V3 Swap \u30ed\u30b0\u3001\u9001\u4fe1\u8005\u306e\u30c8\u30fc\u30af\u30f3\u6b63\u5473\u5897\u6e1b \u00d7 llama \u5b9f\u4fa1\u683c \u2212 \u9001\u4ed8\u30cd\u30a4\u30c6\u30a3\u30d6 \u2212 \u30ac\u30b9\uff09", "count_24h": 4, "est_

```

# ds_scout_bridge_ce_swaps を直した（2026-12-15、fix_unit）

## 仮説
- notes/earners に並ぶ optimism の scout 記録 12 件のうち 10 件が ds_scout_bridge_ce_swaps の出力で、そのうち 9 件が est_profit_usd_24h がマイナス。しかも count_24h が全部 24 で、scoreboard の latest.scanned_swaps（24）と同じ＝スキャンした Swap の総数を各アドレスに付けていた疑いが強い。
- マイナスの行は「稼いでいる相手」ではないので、作り手が notes/earners を読むときにノイズになり、母数を増やす漏斗（あいかわ原則）を濁らせる。

## 測定方法
- 中継の optimism research レーンだけで、V2/V3 の Swap ログ → tx → receipt を読み、送信者のトークン正味増減 × DefiLlama 実価格（トークンの decimals は eth_call で取得）− 送付ネイティブ − ガス を出す。手口は変えない。
- 変更後：(1) 推定利益がプラスで 2 回以上のアドレスだけを上位 10 件に書く、(2) count_24h はアドレスごとに数える、(3) 24 時間の観測を state に貯めて集計する（窓は 300 ブロック・1 回 MAX_TXS 60 件、1 回 60 秒以内）。

## 結論の見込み
- notes/earners の optimism 行から負の利益が消える。本当に稼ぐアドレスが居れば count_24h がアドレスごとにばらける。居なければ earners は空になり、optimism の薄いプールは狙いではないと「取れなかった記録」に残せる。
- 中継が getLogs を断る場合は errors が増えるので、その時点で別チェーンへ広げずに止める判断材料になる。

## 前後で比べる指標
- notes/earners の optimism 記録のうち est_profit_usd_24h < 0 の割合：0.9 → 0
- count_24h が同じ値で並ぶ行の割合：1.0 → 0
- txs_priced（1 回あたり）：24 → 20 以上
- errors：0 のまま（getLogs が通っていることの確認）

