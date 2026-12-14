# なぜ利益が 0 のままか（2026-12-14 12:30 JST、オーナー依頼の調査）

データ：wiki status 12:15 JST（各 stats.json、runner / runner_ds の成績表、beefy_check.json）、notes/earners（91件）、notes/2026-12-13-2045-dune-liquidation-market-map.md。

## 結論（重い順）
1. **見えているのは「残りもの」だけ。** 数分おきに健全性を見て回る作りなので、取れる清算は他者が同じブロック〜数秒で取り、こちらには「誰も要らない」ポジションしか残らない。
   - Morpho Ethereum：清算ラインを割った 1,366 件のうち 1,338 件が不良債権（担保なし）。shot 44 のうち 39 が不良債権、推定純益 -39.39 ドル。
   - Aave の放置候補 2 件は、どちらも凍結市場で返済資産・担保が動かせないもの（検証済み）。
   - Morpho Base は 9〜12月に約2.7万件・ボーナス約2,700万ドル（Dune）の最大市場なのに、bot の shot は 0。良い清算は全部、価格更新の直後に他者が取っている。
2. **取り逃しを測っていない。** 清算 bot は「自分が先に見つけたもの」しか記録せず、他者が取った清算（件数・ボーナス・どれだけ速かったか）を数えていない（Aave の winners={}、Morpho の lost_lag_sec=[]）。だから「機会が無い」のか「遅すぎて負けている」のかを区別できない。scout も直近 25分〜1.7時間しか見ておらず、events_24h=0 になっている。
3. **「競争の少ない場所」にはお金も無い。** Soneium の裁定は1回の最大 0.008ドル（730回すべて計算モデル上だけ）、celo・ink・robinhood の裁定は機会0で停止。稼いでいる相手（notes/earners）の利益の大半は Optimism・Arbitrum・Linea の裁定（multi-hop swap）と Ethereum の清算で、どれも競争の激しい場所。
4. **見かけの報酬が偽物だった。** Beefy の callReward() は 52ドルと出るが、実際に呼んだ人へ払われるのは 0.01ドル（simulateV1 で確認）。古い 175.66ドルもこれ。Liquity の償還は -203ドル（BOLD に割引が無い）。Comet のオークションは在庫 0。
5. **インフラの穴で一部が見えていない。** Aave の Arbitrum は 413 Payload Too Large で 251回エラー（L2 で一番大きい Aave 市場がほぼ見えていない）。Euler の Base は無料 RPC が直近1万ブロックしか返さず、借り手を 3 人しか見つけられていない。中継の research レーンが容量切れ。
6. **相場が静か。** 清算ボーナスの9割以上は 11/1〜12/3 の急落に集中。ETH は約1,470ドルで落ち着いていて、今は清算自体が少ない。
7. **稼いでいる相手の数字が未検証。** notes/earners の推定利益合計 14.6万ドルのうち 11.9万ドルは Optimism の1件（24時間に3回）で、scout の計算が借りた額を利益に数えている疑いがある。速さ勝負かどうか（won/lost）が分かっているのは 56件中 3件だけ。

## 次にやること（効く順）
A. 清算 bot に「取り逃し」の計測を入れる：他者の LiquidationCall / Liquidate を全部記録し、ボーナス・ブロック、こちらが事前に見つけていたか、価格更新から清算までのブロック差を出す。最初は Morpho Base・Aave Polygon・Arbitrum。これで「取れたはずの金額」と「必要な速さ」が数字になる。
B. 速さに対応する：取り逃しの数字が大きければ、ポーリングをやめて価格更新（オラクル）イベントで動く形にする（有料 RPC の WebSocket が要る。費用はオーナー判断）。
C. インフラの穴を直す：Arbitrum のまとめ要求を小さく分ける、Euler の過去分は 1万ブロックずつ新しい方から、または有料 RPC。
D. earners の数字を検証する：上位 10 件の取引を receipt で読み直し、借りた額を利益に数えていないか確かめる。

## 着手（2026-12-14 12:55 JST、オーナー「A・B・C・D 全部」）
- A：`bots/u_liq_missed`（runner の単位、2分ごと）。Morpho Base・Aave Base・Aave Polygon・Aave Arbitrum の清算をすべて読み、1件ごとにボーナス・清算者のガス代・「1ブロック前／12秒前／60秒前／300秒前に清算できたか」を記録。scoreboard の latest.summary_24h に、件数・ボーナス・速さの内訳（same_block＝速さ勝負）・slow_catchable（60秒以上前から取れてガス後プラス）・上位の清算者が出る。opportunities / est_net_usd は slow_catchable の新規分。
- C：
  - liq_paper_aave の multicall を、413 で断られたら半分にしてやり直すようにした（Arbitrum のエラー 251 回の原因）。
  - 中継：古いブロックを断るエラー（keyless の「直近1万ブロックだけ」、missing trie node、header not found）と 413 を、別の提供元に回すようにした（Euler Base の遡り、u_liq_missed の過去ブロックの読み出しのため）。文字列のエラーを返す提供元で落ちないようにした。
- D：`bots/u_earner_verify`（6時間ごと）。notes/earners の上位10件の証拠の取引を receipt で読み直し、ERC20 の出入り − ガス代で 1 取引の純益を出して、ノートの推定と比べる（plausible / overstated / no_profit）。
- B：A の数字（same_block の割合と、slow_catchable_net_usd）を 24〜48 時間見てから決める。same_block が大半なら、価格更新（オラクル）のイベントで動く作りに変える。その時に有料 RPC（WebSocket）が要る。

## 判断の基準（前もって決めておく）
- slow_catchable_net_usd が 1日 10 ドル以上の市場がある → 既存の清算 bot の見回りを速くする（1分以内）で取りにいく。
- same_block が 8 割以上 → B（価格更新で動く作り）。有料 RPC を入れる。
- どちらも小さい → 清算はやめて、D で plausible だった稼ぎ手の手口（裁定など）に資源を回す。
