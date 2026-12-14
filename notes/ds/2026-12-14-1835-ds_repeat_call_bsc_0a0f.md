# ds_repeat_call_bsc_0a0f（DeepSeek 作り手、2026-12-14 18:35 JST、new_unit）

## なぜ
判定 2026-12-14 18:20 が両側の取引でガス後 +1.5〜+2.8 ドル/件と確認した bsc-0x0a0f9f7b の往復手口を、まだ ds_ 単位が追えていない稼ぎ手として paper でまねる。既存の ds_copy_call_bsc は BSC の getLogs 250 ブロック制限で txs_checked 0 なので、ERC20 Transfer を topic で絞り 200 ブロックずつカーソルで前進させて同じ失敗を避ける。

## まねる相手（根拠）
notes/earners/bsc-0x0a0f9f7b.md : bsc 0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126 → 呼び出し先 0x278d858f05b94576c1e6f73285886876ff6ef8d2、selector 0x0dac3134。u_earner_follow の判定は plausible（12/12 件が価格付き・プラス 91.7%・合計 +1.46 ドル・ガス平均 0.0039 ドル）、判定 notes/judge/latest.md（18:20）が「両側の取引でガス後 +1.5〜+2.8 ドル/件」と確認。

## 試運転の結果
```
{"chain": "bsc", "earner": "0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126", "target": "0x278d858f05b94576c1e6f73285886876ff6ef8d2", "races": [], "excluded": {}, "head": 139274765, "range": [139274166, 139274765], "skipped_blocks": 0, "logs": 0, "txs_checked": 0, "priced": 0, "tokens_seen": 0, "native_price_usd": 444.01895925, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "cum": {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0}}

```

# ds_repeat_call_bsc_0a0f（2026-12-14 作成、DeepSeek）

## 仮説
- 判定 2026-12-14 18:20 が「両側の取引でガス後 +1.5〜+2.8 ドル/件」と確認した bsc 0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126（notes/earners/bsc-0x0a0f9f7b.md、selector 0x0dac3134、呼び出し先 0x278d858f05b94576c1e6f73285886876ff6ef8d2）をまねる。BSC のガスは 1 件 0.004 ドル程度なので、1〜2 ドルの往復がそのまま残る。
- 既存の ds_copy_call_bsc は BSC の getLogs「直近 250 ブロックのみ」で txs_checked 0 のまま。ここでは ERC20 Transfer を topic（送信者・受信者の両方）で絞り、200 ブロックずつカーソルで前進させて同じ失敗をしない。

## 測定方法
- 稼ぎ手宛・稼ぎ手発の ERC20 Transfer を getLogs（topic 指定）で拾い、その取引の receipt で両側を合計する。DefiLlama の実価格（confidence >= 0.9）で USD 化し、実測ガス（gasUsed x effectiveGasPrice x BNB 実価格）と tx.value を引く。
- 片側だけ・価格欠損・総額 0.5 ドル未満（ほこり）は数えず excluded に出す（判定 18:20 の P19 と同じ方針）。
- race は「走査時の head（検知ブロック）」と「その取引のブロック」を比べるだけ。取引は送らないので won は原理的に出ない（unknown か lost）。

## 結論の見込み
- 1日 4〜12 件を捕まえ、positive 0.6 以上、1 件 +0.3 ドル以上なら 1日 +3〜20 ドル。BSC は原資 300 ドル級でも回せる。

## 前後で比べる指標
| 指標 | 前 | 後（目標） |
|---|---|---|
| txs_checked | 0（ds_copy_call_bsc、250 ブロック制限） | > 0 |
| positive / opportunities | — | 0.6 以上 |
| est_net_usd / opportunity | — | +0.3 ドル以上 |
| unpriced 率 | — | 20% 未満 |

## 重複の確認（次の判定で見る）
- ds_copy_call_bsc が同じ稼ぎ手 0x0a0f9f7b を追っている場合は、同じ取引を二重に数えないよう片方を止める。ここは「実測の往復純益」だけを出す（calldata の再実行では利益を主張しない）。

