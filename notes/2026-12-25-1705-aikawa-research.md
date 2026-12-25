# 偵察役のまとめ 2026-12-25 16:20〜17:05 JST（scout-pc）

**いちばん大事なこと：PulseChain で、古い売り場に何時間も残っていた差を集める新しい相手（0xb8dffa03）を見つけた。約 1.24 日で 521 件・約 1,340 万 PLS（約 68 ドル、ガスの前）。ただし取り分は細っていて、V2 どうしの差はもう空。**

## 仕分けた件数
- 流し見の続き：**3,372 件**（1,528 組・33 チェーン、ledger/batch-20261225-1620-hits）。深掘り候補 1（avalanche、1.33 ドル＝まねない）。
- research の単位：**132 本**（結果に取引なし 82 本）。拾った取引 322 件、新しい 11 件の受領書を読んだ。まねる相手 0。
- 台帳 600 行・借り手 400 のうち番地がノートに無い行：0。

## 深掘り（全部 pls）
| 相手 | 測った数字 | 判定 |
|---|---|---|
| 0xb8dffa030c13b4479dcd2adb35b448f098b45511 | 約 1.24 日で +13,395,080 PLS（ガスの前）。1 件は 5.6 時間以上残っていた | 作れる候補（条件つき） |
| 0xff5a9bc1c9124ed68f72b891235a0aa36c23ba75 | 組の余りを skim。約 13.9 日で +12,851,014 PLS（約 65 ドル、ガスの後。うち 1 回きり 約 17 ドル） | 保留（小さい） |
| 0x9c94a054dc3c496a6c8960169a95b9cc7655b1a8 を呼ぶ 22 口座以上 | 1 回 約 +430 PLS、21.8 時間で 4,998 回 | まねない（約 1,750 ドル分の預け入れが要る） |
| 写しの交換口 8 つ（LEND→AAVE・ANT・REP・FEI など） | 差は 1.6〜18% だが池が小さい | まねない |

見つけ方：番地を絞らない発行の印（Transfer の元 0）を pls で読み、毎ブロック出る契約と受け取り手をたどった（12 区間のうち 9 は断られた）。

## DefiLlama の調査（llama_survey）
index.json は 2 周目の Ethereum（chains_done_this_round 0／613、protocol_rows 18,559、protocols_with_candidates 139）。TVL の大きい順に上位 22 プロトコルの候補の番地をノートと突き合わせ、送り主は全部ノートにあった。呼び出し先でノートに無いのは 0x5cd6abe6（ethereum、spark-savings・flying-tulip）だけで、**受領書は読んでいない**。大きい順に受領書を読む分は、この回もしていない。

## 次に作る上位
1. pls の古い売り場の差（earners/pls-b8dffa03）：まず見張りだけ。1 取引で取り消せる形、単位なし、PLS は CASH に無い。
2. 前の回から：fb_mint_steth_pls の数字を見る、pls の cDAI の清算。
5 件には届かない。台帳に足すべき署名：なし。

## 未確認
- 0xb8dffa03 の入出金と負けた回のガスの合計、V3・Mooniswap・Curve の写しに今残る差。
- 0xff5a9bc1 への外からの入金の有無。
- skim の余りは、bsc・polygon・avalanche・ethereum・base・gnosis の 9,800 組だけ（総数のごく一部）。
- 全部のテスト（6 組）：5,647 passed・2 skipped・**1 failed**（tests/test_fb_liq_crvusd_mint_eth.py::test_gate_and_manifest、builder-fable-pc の単位で、この回の変更ではない）。
