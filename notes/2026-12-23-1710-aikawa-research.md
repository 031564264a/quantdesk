# 偵察のまとめ 2026-12-23 17:10 JST（scout-pc）

- 仕分けた件数：流し見の当たり **636,161 件**（累計。前の回から 5,173 増。48,463 組、サーバーの値だけ）。深掘り候補 11 組のうち 5 組の受領書を読み、全部 まねない。残り 6 組（ethereum 5・robinhood 1）は公開ノードで読めず **未確認**（依頼 1702-cands、21 件）。
- 受領書：この回の依頼 850 件（gather 808・research 42）のうち届いて読めた 181 件と、前の回の遅れて届いた 220 件を仕分けた。深掘り候補 0。
- 足あと（新しい探し方）：8 契約・14 チェーンの 12-05 の取引 1,509 件、受領書 708 件。
- research の単位：**132 本**（結果に取引の無いもの 79）。拾った取引 352 件、うち新しい 42 件。
- DefiLlama：chains_done_this_round 313／376、tvl_share_done 1.0、protocols_with_candidates 171。候補の行 286 は全部ノートに出てきた相手。この回に判定した行は 9（zksync の Venus・Aave v3、arbitrum の Venus、plasma の Fluid、RollX、EZMoney、Prodigy.Fi、Multiplier、Planet）。候補の無い行の理由：no_logs 3,565・adapter_unreadable 3,956・no_contract_on_chain 1,090。

## 深掘りした相手
| 相手 | 測った数字 | 判定 |
|---|---|---|
| **zkSync の清算**（0xec06c27b、受け取り口 0x88888d68） | 12-05 の半日で 約 960 ドル。ガスの競り合いなし、だれでも呼べる。残りは 0〜2 秒（11-21 には 24〜37 秒の件があった） | 保留（速さが要る。zkSync に契約を置けるか未確認。limits.yaml に無い） |
| Arbitrum の Venus Core（0x317c1a57） | 12-05 に 13 件以上。+116〜+267 ドルの件がある | まねない（残りは 0〜1 ブロック） |
| Plasma の Fluid の金庫 6 個 | 12-05 の半日に 67 件、6 者の合計 約 236 USDe ほか | まねない（小さい） |

## 次に作る上位
**「速さを競わず作れそう」で証拠のそろった新しい候補は、この回も無い。** いちばん近いのは zkSync（quantdesk に清算の単位が 1 つも無いチェーン）だが、いまの残り時間では本番の単位の速さに合わない。

## 答え待ち
1630-crash-robinhood-2・3（0・1 は 0 件）、1631-footprint-{base,bsc}、1642-footprint-arbitrum-tx（648 件）、1652-venus-zksync-hist-0〜2、1702-cands-{ethereum,robinhood}、1628-gather-{bsc,ethereum}、1605-whlp-borrowers（0 は読めた、1 は 100 区間中 23・2 は全部がエラー、3〜9 は未着）。

## 台帳に足す署名（提案）
- Venus の隔離型の LiquidateBorrow は印が Compound v2 と同じ（0x298637f6…）だが、清算者・借り手・担保が topic に入る（4 つ）。台帳が data だけを読むと、返した額と借り手を取り違える。
- Fluid の LogLiquidate 0x80fd9cc6b1821f4a510e45ffce6852ea3404807b5d3d833ffa85664408afcb66 を plasma にも。
