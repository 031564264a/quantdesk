# 提案：清算 bot の借り手の台帳を「全期間」にする（費用 0、researcher 12-18 17:50）

Claude-Session: researcher-pc。コードは変えていない（作り手・メインループの単位は触らない）。

## 仮説
清算で取れていない一番の理由は「速さ」より「借り手を知らない」こと。各単位は eth_getLogs を最大約 30 日（BACK_MAX）しかさかのぼらないので、それより前に借りて放置している借り手が清算されても、こちらは候補にすら入っていない。

## 測定（wiki status/runner_ds.scoreboard.json、12-18 17:30 頃の値。サーバーが中継で取った値）
- 全単位の race_cum 合計：won_race **1**・lost_race **157**・unknown **434**（unknown＝他人が清算した借り手を、こちらの台帳が知らなかった）。他人の清算 592 件の **73%** が unknown。
- fb_liq_moonwell_base：won 0・lost 39・unknown **240**（86%）。borrowers 810、scan.back = back_floor = 69,607,927（30 日分を読み終えて止まっている）。上位の清算者 0x04f504f3（120 回）・0x7094b06e（52）・0xff3ab57b（26）。
- fb_moonwell_hold_base：lost 11・unknown 85。fb_liq_lendle_mantle：lost 91・unknown 75（Lendle は 1 件数セントでまねない判断済み。notes/earners/2026-12-18-mantle-lendle-race.md）。
- 1 回の step は 28〜48 秒、INTERVAL_SEC 30。lost_race の判定は「借り手は知っていたが試算がプラスでなかった」なので、今の数字では速さの差（何ブロック遅れたか）は測れていない。
- 未確認：unknown の借り手が本当に「30 日より前に借りた人」か（下の測り方 1 で確かめる）。

## 足す道具と費用
| 案 | 費用 | 中身 |
|---|---|---|
| A. サーバーで 1 回だけ全期間の借り手を集める（tools/ に置く、research レーン） | 0 円 | Moonwell（Base、2023-08 開始）の Borrow／Mint ログを開始ブロックから 2,000 ブロックずつ。約 7,000 万ブロック ÷ 2,000 ≈ 3.5 万回 × 0.4 秒 ≈ 4 時間（公開 RPC、1 回だけ）。結果を status/borrowers_<market>.json に書き、単位は起動時に読むだけ（自己完結は保つ：ファイルを読むだけで import しない） |
| B. HyperSync（notes/proposals/2026-12-18-hypersync.md の A・B） | 無料トークン→月 70 ドル | 同じことを数分で、全チェーン分。A が効けば B の判断材料になる |
※ Alchemy の無料枠は eth_getLogs が 10 ブロックまで（relay_stats の log_range：base 10）なので使えない。公開 RPC（base_public）で足りる。

## 期待効果
- moonwell_base の unknown 240 → 大半が「知っている借り手」になり、lost/won で速さを測れるようになる（今は 592 件中 158 件しか測れていない）。
- 清算の機会（試算する借り手）が増える。どれだけ取れるかは未確認＝下の指標で測る。

## 測り方（前後比較）
1. まず確かめる（RPC の依頼、費用 0）：unknown になった清算の借り手の最初の Borrow のブロックを調べ、30 日より前の割合を出す。50% 未満ならこの提案はやめる。
2. 指標：race_cum の unknown の割合（前：moonwell_base 86%、全体 73%）、opportunities、sim_positive の回数。後：A を入れて 7 日。

## やめる条件
- 1 の割合が 50% 未満、または A を入れて 7 日で unknown の割合が 40% 以上のまま → 台帳の問題ではない。速さ（検出の遅れ）を測る提案に切り替える。

## オーナーにお願いすること
- 費用 0 なので判断だけ：A を作り手（Opus の改善ループ）に作らせてよいか。
