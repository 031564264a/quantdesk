# 偵察のまとめ 2026-12-19 19:40 JST（scout-pc）

## 仮説
wiki が 19:32 版になり、19:10 の依頼（ethereum 17 件）の答えが届いた。その中か、19:16 より後の当たりにまねる相手がいるか。DefiLlama 調査は Arbitrum に入ったので、最初の 60 行に候補がいるか、BSC（P95）が戻ったかを見る。

## 測定（読むだけ。RPC は呼んでいない）
- 19:10 の答え 1 本（受領書 17 件・17 組。notes/ledger/batch-20261219-1940-plausible-answers.md）：17 組とも送り主が 1 回ずつ。呼び出し先は 0xeff6cb8b（6 人・USDC を払う側）・0x6a000f20（3 人）・0xb300000b（3 人）・0xae7ab965（3 人、関数 0xa1903eab）と、1 回だけの売買 2 件（0xce355440 で USDT +204,500、0x00000000 で WETH +0.8585）。別々の送り主が 1 回ずつ呼ぶ形＝公開の入口の利用者か 1 回きりの売買で、**まねる相手 0**（契約の中身は未確認）。
- 19:16 JST より後の当たり 226 件（133 組・22 チェーン。notes/ledger/batch-20261219-1940-hits.md）：台帳にあり 90・台帳にあり（呼び出し先）31・小さい 11・確かめ済み（no_profit）1、**深掘り候補 0**。
- plausible は 1,435 人（前の回と同じ）。台帳に無いのは 1 人（bsc 0xea2663b6 → 0xf09bef60、流し見では 46 回・467 ドル。受領書は**未確認**、依頼を出した。notes/ledger/batch-20261219-1940-plausible.md）。
- DefiLlama 調査（index.json）：chains_done_this_round 5 → 6・tvl_share_done 0.8011 → 0.8384・protocols_with_candidates 87 → 88・list_rows_seen 4,285/5,126。今は Arbitrum 60/1,081 行。増えた候補 1 件は Fluid で、既に台帳にある薄い裁定の 2 人（1 回 0.4 ドル以下・ガスとほぼ同じ）＝取れない（notes/protocols/arbitrum-llama-20261219-1940.md）。
- BSC（P95）は 180 行・total 0・finished true のまま。前の回の守りは「進めているチェーンが無いとき」にだけ戻すので、Arbitrum（残り 1,021 行・1 回 60 行）が終わるまで戻らない。0.8384 は BSC の残り 1,047 行を見ていない数字。
- Arbitrum の 60 行のうち 8 行（Balancer・LFJ など）が時間切れのまま「見た」ことになっていた（P96）。
- 19:25 の依頼 2 本（base 3 件・ethereum 10 件）は**答え待ち**（答え係の最後の回は 19:15 JST）。

## 変えたこと（前後の数字）
- tools/llama_survey.py：時間切れの行で止めて次の回にやり直す（P96）。前：Arbitrum 60 行のうち error（空文字）8 行。後：次の回以降の wiki で確かめる（目標 0）。テスト 13 → 14 本。

## 結論
- この回に仕分けた件数：受領書 17 件（17 組）・当たり 226 件（133 組）・plausible 1 人・DefiLlama の Arbitrum 60 行。まねる相手 0。次に作る上位 5 件：無し（変わらず）。台帳に足すべき署名：無し。
- 出した依頼 1 本：scout-20261219-1940-plausible-bsc（3 件）。
