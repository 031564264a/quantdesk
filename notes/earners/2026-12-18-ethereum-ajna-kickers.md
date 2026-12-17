# ethereum Ajna の kicker・taker（オークション清算）（2026-12-18 03:30 JST、Opus 調査）

- 手口：Ajna の清算オークション。kicker が債務に比例した担保（bond、quote トークン）を置いて借り手を kick → 支払額で決まるダッチオークション（開始値 256×max(HTP, NP, 参照価格)、最長 72 時間で 0 へ下がる）を taker が take / arbTake / depositTake で取る。
- チェーン：ethereum（最大の場）。Base にもプールあり（KeeperHub の Ajna プラグインは Base 8453 の cbBTC/usBTCd・usBTCd/webmx だけ）。Arbitrum・Polygon の配備は読んだ資料には載っていない（未確認）。
- 稼ぎ手（読んだ数字。私は受領書を測っていない）：
  - kicker 16 者・平均 +242.06 ドル。1 者「0x9ba7…」（記事で先頭だけ、全アドレス未特定）が合計 +8,216.82 ドル。
  - 1 回の最大 +3,943.69（rETH/WETH）、+2,465.12（sUSDe/DAI）。最悪 −2,567.85（st-yCRV/DAI、2024-05-03、DAI の bond を 100% 失う）。
  - 48 件の kick のうち 23 件は kicker 自身が take。
- 規模（記事時点 2024-09）：オークション 48 件、差し押さえ担保 約 307 万ドル、返済債務 約 246 万ドル。
- 速さ：**遅い。** kick から最初の take まで平均 7 時間 06 分（外れ値 3 件を除くと 6 時間 17 分）。多くは 1 回の take、2 回が 8/47、最多 8 回。
- 換金ルート：take は担保を DEX／アグリゲーターで売る（keeper の契約経由）。arbTake／depositTake はプールの貸し手の quote と交換し、外の DEX が要らない。
- 元手：kick には bond（quote トークン、債務に比例、割合は資料に無し）が要る＝自己資金。take は契約＋DEX で元手を小さくできるが、読んだ資料にフラッシュローンの記述は無い。
- 注意：kicker が得をする条件が資料で逆（Block Analitica「清算価格が NP より下なら得」、KeeperHub「NP 以上で清算されたら報酬」）。白書で確かめるまで kick は作らない。taker 側は bond が要らず損は「払った額 − 担保の売値」だけで、遅いので速さ勝負にならない。
- quantdesk のカバー：無し（notes に名前だけ、bots・agents に無し）。
- まね方：まず paper で「Base の Ajna プールの Kick イベント → オークション価格が DEX 価格を下回った時点で take したらの受領書」を記録する taker 専用の単位。Ajna のプール工場アドレスは faqs.ajna.finance の配備表から取る（未読）。
- 出典：
  - https://blockanalitica.substack.com/p/ajna-liquidation-analysis（2024-09-13 の記事、保存版）
  - https://docs.keeperhub.com/plugins/ajna（一部は要約経由）
  - https://github.com/EdNoepel/ajna-keeper（ミラーで読んだ。ArbTake は最高価格バケットより設定 % 下で発火、Take は DEX 価格より設定 % 下で発火、keeper の EOA が持つ契約が要る）
  - **このセッションからは RPC・DefiLlama に届かず（接続拒否）、Dune は読み取り専用で保存結果も無い。** 数字はすべて読んだもの。
