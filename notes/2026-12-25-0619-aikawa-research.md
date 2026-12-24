# 偵察役のまとめ 2026-12-25 05:36〜06:19 JST（scout-pc）

**いちばん大事なこと：rsk の Sovryn の清算は、元手なしの 1 取引で取った相手 0x0f419603… が見つかった（+0.000633 WRBTC、2026-10-27 07:39）。ただし再開した時に取れる見込みは、前の回の「約 7,000 ドル」ではなく 約 200 ドル**（売り場の深さで計算し直した。earners/rsk-0f419603）。

## 仕分けた件数
- 流し見の続き **3,387 件**（1,606 組・34 チェーン）と **4,705 件**（2,062 組・33 チェーン）。2 回の範囲は 12-25 05:05 と 05:18 からで、重なりは数えていない。深掘り候補 5 組：3 組は受領書で「手元の通貨を売っただけ」（ethereum 0xdee2f2b8・base 0xc480a048）と買い（ethereum 0x533d8808）、ethereum 0x3a263ead は大勢が使う売買の入口 0xae5bbf63 の利用者、fraxtal 0xb7f291c9 は依頼 scout-pc-20261225-0605-fraxtal-0xb7f291c9 の答え待ち。まねる相手 0。
- 台帳（tx_skim・event_ledger）の新しい行 0。
- research の単位 **132 本**（結果に取引なし 79 本）、新しい取引 33 件を公開 RPC の受領書で全部読んだ：片側の両替・運営の係と、mantle で +0.12〜0.50 WMNT（ガス 0.09〜0.20 MNT）の小さな裁定。新しい稼ぎ手 0。
- 累計は数え直していない。

## 深掘り
| 相手・仕組み | 測った数字 | だれでも呼べるか | 判定 |
|---|---|---|---|
| **rsk 0x0f419603…（Sovryn の清算）** | 0x4f0beabc… で +0.000633 WRBTC、ガス 0.0000163。割れたのと同じブロック。元手なし。直近 14 日 0（11-01 から停止） | 止まる前は はい | 再開待ち |
| rsk 0x8544e7d9…（同じ仕事を手元のお金で） | 清算 5 本（08-27・10-27） | 同上 | まねない（元手が要る。SOV を持つ形） |
| arbitrum Sentiment v1 | 口座 30,461。担保が借金より多い割れは 22 個・合計 0.000085 ETH | はい（1 口座で確かめた） | 作らない |
| berachain Beracana | 割れた 28 個（約 184 BERA・1,826 NECT） | いいえ（not liquidator） | 許可制 |
| flr Lodestar Protocol | 開いている貸付 1 件、期限 2027-01-19 01:28 JST | そう見える（未確認） | 保留 |
| 止まっている貸し借り 25 個 | Core の Avalon 型 約 737 万ドルなど | — | 再開で黒字と言える所なし |
詳しくは protocols/multi-numbered-positions-20261225-0606・protocols/flr-0x9b479f47。

## DefiLlama の調査（3b）
index.json：chains_done_this_round 589／613、tvl_share_done 1.0、行 18,903、protocols_with_candidates 171（変わらず）。この回に契約を読んで判定した行 7（どれも no_logs か no_candidate）：Sentiment（arbitrum）・QiDao（番地が未見だった金庫 11 個）・Beracana（berachain）・Scientix（bsc）・Lodestar Protocol（flr）・Priors と HedgeHood（robinhood）。取り手あり 0。

## 次に作る上位
すぐ作れる新しい候補は **0 件**。
1. rsk の Sovryn の清算（再開待ち・約 200 ドル、1 取引で取り消せる形、清算の単位は quantdesk に無い）。増やす鍵は DOC → DLLR の両替が動くか。番地がまだ分からない（DLLR の owner は時間差の実行の契約だった）。
2. 2027-01-21 01:28 JST に flr の loans(3) を見る。
3. scout_batch_enumerable.py を、まだ聞いていない分類（Yield・Derivatives・Farm）に当てる。
台帳に足すべき署名：なし（Sovryn の清算は関数 liquidate(bytes32,address,uint256)＝0xe4f3e739 で確かめた。イベントの印はログが読めず未確認）。

## 未確認・失敗・自分の誤り
- 前の回に Sovryn の残りを係の値段だけで「約 7,000 ドル」と書いた。売り場の深さを先に見るべきだった。
- 数の関数を全部の分類（1.5 万番地）に当てる走査は、公開ノードに重いので途中で止め、13 分類にしぼった。
- 全テスト（05:36 の版）は 4,955 件が通った。この回に足したテスト 3 件は通っている。足した後の全テストは流していない。
