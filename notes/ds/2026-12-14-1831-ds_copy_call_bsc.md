# ds_copy_call_bsc（DeepSeek 作り手、2026-12-14 18:31 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md 18:20）の DeepSeek への指示どおり、ds_copy_call_bsc は BSC の getLogs が「直近250ブロックのみ」制限で毎回失敗し txs_checked 0・errors 4 のままだった。走査を 1 回 200 ブロック以内の窓に分けて state に進捗を持たせ、稼ぎ手 3 人の (to, selector) 一致取引を receipt の実測（ERC20 純増×llama 実価格−実測ガス−tx.value）で測れるようにする（新規ではなく fix）。

## まねる相手（根拠）
notes/earners/bsc-0x0a0f9f7b.md（送信者 0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126、呼び出し先 0x278d858f05b94576c1e6f73285886876ff6ef8d2、selector 0x0dac3134、12/12 件プラス 91.7%・合計 +1.46）、notes/earners/bsc-0x9f842adb.md（0x9f842adbf9c98c6bff81c8f3b8f79836df32f7e7、0x2fba633d7b9bfe947cfa7d2d86aef05014b41024、0x50e003be、1件 +0.55〜+2.35）、notes/earners/bsc-0xe7cd22dd.md（0xe7cd22dd19f5738b49232152933c85cf585bb873、0xe2fa480bd15c45574ccd3e7d6c95dd911bc7a238、0x67656e33）

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 3, "windows_ok": 3, "windows_err": 3, "txs_seen": 0, "copies": 0, "latest": [], "head": 139274189, "range": [139273789, 139274188]}

```

# ds_copy_call_bsc の fix（2026-12-14 18:35 JST）

## 仮説
BSC の稼ぎ手 3 人（0x0a0f9f7b・0x9f842adb・0xe7cd22dd）の手口は「同じ呼び出し先・同じ selector」の往復で、探索の失敗は手口側ではなく走査側（BSC の無料提供元が getLogs を直近 250 ブロックしか返さない）にある。窓を 200 ブロック以下にして state.next_block で進めれば、txs_checked 0 の詰まりは解ける。

## 測定方法
- eth_getLogs を address=稼ぎ手、fromBlock/toBlock を 200 ブロック以内の窓で呼び、1 step で 2 窓進む。
- 拾った tx が「from=稼ぎ手 かつ to=同じ契約 かつ input が同じ selector」なら手口一致とし、receipt の ERC20 Transfer 純増×llama 実価格 − tx.value×BNB 実価格 − 実測ガス（gasUsed×effectiveGasPrice×BNB 実価格）で純益を出す。価格は confidence>=0.9 のみ。
- 測れない（価格欠損・ログ無し）ものは数えない（opportunities を増やさない）。

## 前後で比べる指標
- 前（12-14 18:20 判定時）: txs_checked 0、errors 4（4 回連続で getLogs 失敗）。
- 後: windows_ok>0、txs_seen>0、copies>=1（24 時間）、errors の増分が windows_ok を超えないこと。
- 良し: 24 時間で copies が出て est_net_usd が正の回がある。悪し: windows_err が増え続ける、または 24 時間 copies=0 のまま。

## 結論の見込み
走査詰まりが取れれば、稼ぎ手 3 人の取引の実測（notes では +0.55〜+2.35 ドル/件）がそのまま paper の copies として出るはず。追随が遅い（ブロックを遡れない）ため速さ勝負は unknown のまま。

