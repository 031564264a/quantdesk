# ds_copy_call_bsc（DeepSeek 作り手、2026-12-14 17:40 JST、new_unit）

## なぜ
判定役の指摘どおり、いま足りないのは『本物と確認済みで、かつ u_earner_follow でプラス率の高い稼ぎ手』をまねた単位。BSC の 0x0a0f9f7b（プラス率 91.7%・中央値 0.0348 ドル・平均ガス 0.0039 ドル）の反復呼び出し 0x0dac3134 を、別チェーン（polygon の cx_polygon_small_repeat と重複しない BSC）へ広げて paper で測る。

## まねる相手（根拠）
notes/earners/bsc-0x0a0f9f7b.md（本物と確認済み 2026-12-14 13:10 JST）／稼ぎ手 0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126 → 呼び出し先 0x278d858f05b94576c1e6f73285886876ff6ef8d2、関数 selector 0x0dac3134、証拠取引 0xe6d8ba1c2637a826b8d6e12ab27a7b4482820bd68527b573c5af769d43a49838・0xd53dd470ea7490823d591374d6e11841d39fbe4b3de37f399ad9be21edf37e67／u_earner_follow の実測 12 取引・プラス率 0.917・純益中央値 0.0348 ドル・平均ガス 0.0039 ドル

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "chain": "bsc", "head": 139267451, "scanned_blocks": [139266551, 139267451], "txs_checked": 0, "copyable": 0, "replay_ok": 0, "unpriced_txs": 0, "targets": ["0x278d858f05b94576c1e6f73285886876ff6ef8d2"], "races": [], "rows": [], "sec": 0.75}

```

# ds_copy_call_bsc：BSC の本物の稼ぎ手の反復呼び出しをまねる（2026-12-14 17:55 JST）

## 根拠（まねる相手）
- notes/earners/bsc-0x0a0f9f7b.md（本物と確認済み）：0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126 → 0x278d858f05b94576c1e6f73285886876ff6ef8d2、selector 0x0dac3134、24 時間 4 回・推定 +4.98 ドル・平均ガス 0.0034 ドル。
- u_earner_follow の実測（plausible）：12 取引・プラス率 91.7%・純益中央値 0.0348 ドル・平均ガス 0.0039 ドル・価格評価できた取引 12/12。
- 同じ 0xd9f0f7f5 系の polygon の手口は cx_polygon_small_repeat が担当しているので、**別チェーン（BSC）・別契約**へ広げた（同じ手口の重複を作らない）。

## 仮説
この稼ぎ手は「同じ契約の同じ関数を、条件が揃ったときだけ繰り返し呼ぶ」型で、1 回あたりの取り分は小さいがプラス率が高い。ならば (a) calldata に本人アドレスが埋まっておらず（＝第三者が同じ呼び出しをしても取り分が自分に入る）、(b) 気づいた後も eth_call が通る（＝エッジが一過性で消えていない）取引だけを数えれば、自分の paper 実行でも同じ純益が見込めるはず。

## 測定方法（すべて実際の値）
1. 直近ブロック（初回 900、以降は取りこぼしを持ち越して最大 2,000）の当該契約のログから取引ハッシュを拾う。
2. eth_getTransactionByHash で from=稼ぎ手 / to=契約 / input 先頭 4 バイト=0x0dac3134 のものだけ残す（それ以外は除外理由に数える）。
3. receipt の Transfer ログから稼ぎ手視点の ERC20 入−出を取り、llama（無ければ dexscreener の最も深いペア）の実価格×小数桁で評価。送った native（value）も引く。
4. 実測ガス＝gasUsed×effectiveGasPrice×BNB 実価格（llama/dexscreener）を引いて純益。価格・小数桁・ガスが欠けたら純益にせず『評価不能』に分ける。
5. calldata の 4 バイト以降に稼ぎ手のアドレスが現れる取引は copyable=False（横取り不可）として機会から外す。
6. 稼ぎ手のアドレスで同じ calldata を latest に eth_call し、replay_ok を測る（エッジが残っているか）。
7. 速さ：detect_block=こちらが気づいた head、winner_block=実際に入ったブロック。気づくのは必ず入った後なので race は lost と記録する（mempool は見ない・割り込まない）。

## 結論の見込み
- 強気：1 回 1.2 ドル級（scout の 4 回で +4.98 ドル）が再現すれば、24 時間で 3〜4 ドル。プラス率 0.9 なので positive も伸びる。
- 弱気：この契約が BSC の MEV 競争の場で、気づいた時点でエッジが消えている（replay_ok=False）。その場合は「まねても間に合わない」が数字で残る（cow_settlement 型の記録）。
- 最悪：calldata に本人アドレスが入っていて copyable=False ばかり → この稼ぎ手は第三者が横取りできない私人向け関数で、まね対象として不適。そのときは 24 時間で opportunities 0 になり、下の demote 条件で止める。

## 前後で比べる指標（この単位の変更前＝scout の実測／変更後＝この単位の数字）
| 指標 | 変更前（scout / follow） | 変更後（この単位で測る） | 良い印 |
|---|---|---|---|
| 機会/24h | 4 回（scout） | opportunities | 3 件以上 |
| 純益/機会 | 1.245 ドル（scout）／0.0348 ドル（follow 中央値） | est_net_usd/opportunities | 0.05 ドル以上 |
| プラス率 | 0.917（follow） | positive/opportunities | 0.6 以上 |
| 横取り可否 | 未計測 | copyable 率 | 0.5 以上（新規） |
| エッジの残存 | 未計測 | replay_ok 率 | 0.5 以上（新規） |
| 中継への負荷 | — | errors・sec・txs_checked | errors 0〜1、sec < 45 |

## 止める条件（demote）
24 時間で opportunities 0 かつ est_net_usd 0（イベントが来ない／copyable 0）、または unpriced_txs が txs_checked の半分以上が続く（価格が取れず推定にならない）なら、判定役に demote を上げる。

## 前提と限界（正直に）
- est_net_usd は「稼ぎ手が実際に得た純増 − こちらの実測ガス」であり、自分の約定のスリッページは織り込んでいない（上限見積もり）。だから copyable・replay_ok を別に必ず出す。
- 清算・裁定の新規は作らない方針に従い、清算ではない『反復呼び出し』の手口だけを対象にした。
- 署名・送金・鍵・ファイル操作はしない。読むのは中継の paper レーンと llama/dexscreener の公開価格だけ。
