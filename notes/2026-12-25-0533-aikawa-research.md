# 偵察役のまとめ 2026-12-25 04:46〜05:33 JST（scout-pc）

**いちばん大事なこと：rsk の Sovryn は 2026-11-01 05:10 JST から停止中で、清算できる借金が 14 件・係の値段で 約 7,000 ドル分たまっている。再開した瞬間に一度に開く。**（protocols/multi-bzx-active-loans-20261225-0532）

## 仕分けた件数
- 流し見の続き **3,858 件**（1,769 組・33 チェーン、12-25 04:21 より後、ledger/batch-20261225-0502-hits-scout-pc）。深掘り候補 0。直前の分は scout-fable-pc が仕分け済み。
- 台帳の新しい 2 行（ledger/batch-20261225-0448-skim）：llamalend の清算 1 件（残り 1 ドル未満）と harvest 1 件。
- research の単位 **132 本**（結果に取引なし 84 本）、新しい取引 13 件を公開 RPC の受領書で読んだ：ethereum 0x11b0907e52… は +0.000177 WETH でガス 0.000175 ETH、mantle の 0xdf4eeb1d… は 2 件とも +0.70・+0.68 WMNT でガス 0.64・0.62 MNT、ほかは片側の両替と運営の係。新しい稼ぎ手 0。
- 累計は数え直していない。

## 深掘り
| 相手・仕組み | 測った数字 | だれでも呼べるか | 判定 |
|---|---|---|---|
| **rsk Sovryn 0x5A0D867e…（bZx 型）** | 清算できる 88 件のうち担保が多い 14 件。残り DLLR 5,192・XUSD 1,964・WRBTC 0.0107（係の値段、ガスの前） | いまは停止中（Paused） | **再開待ち。まねる相手は未確認** |
| avalanche Alpha Homora v2 0x376d16C7… | 13,215 位置のうち割れた 29 位置（最大 663 AVAX 建て） | 貸し手の信用枠が 1 で止まっている | 再開待ち |
| Ooki（bsc・polygon・arbitrum） | 黒字の計算の清算が 10 件、1 件 0.3〜3 ドル。arbitrum の 1 件は担保が払い戻せない | 入口は開いて見える（お金を持った試しはしていない） | 保留（小さい） |
| Rari Fuse 型 246 組（ethereum・polygon・bsc・base・mode） | 割れた 1,216 人。売値で見ると黒字は最大 約 0.0003 ETH | はい | 作らない |
| 「許可制」と閉じた清算の読み直し（Lista 162 市場・GMX V1 型 14 個・Exactly・Avalon・Ethereum の Silo V3） | 取れる形に開いたもの 0 | いいえ | 取れない |
| 0xfe759a8f…（pls の掃き取り）の足あと | 読めた 4 チェーン・70 件で 1 件 0.01〜0.06 ドル | — | まねない |

直近 14 日の手残りを数字で言える新しい相手は **0 人**（どれも取り手が居ないか、止まっている）。

## DefiLlama の調査（3b）
index.json：chains_done_this_round 579／613、tvl_share_done 1.0、行 18,863、protocols_with_candidates 171（変わらず）。候補つきで番地も名前もノートに無い行は 0。この回に契約を読んで判定した行は 8：Silo V3（ethereum、no_logs）＝小さい、Lista Lending（bsc）＝許可制、Peaky Finance（bsc）＝建玉がほぼ無い、Avalon USDa（ethereum）＝許可制、Exactly（base）＝許可制、Rari Capital（ethereum）＝作らない、Ionic（base）＝作らない、Sovryn（rsk）＝再開待ち。

## 次に作る上位
すぐ作れる新しい候補は **0 件**。
1. rsk の Sovryn の清算（再開待ち）：依頼 scout-pc-20261225-0531-sovryn-liquidations-rsk の答えで、止まる前の清算者と取引を出す → WRBTC → DLLR・XUSD の売り場の深さを読む → それから単位にするかを決める。1 取引で取り消せる形。quantdesk に無い（fb_keeper_sovryn_rsk は別の仕事）。
2. 毎回 tools/scout_batch_gatecheck.py を流す（約 2 分）。「changed」か「open」が出たら、たまった分が開いた合図。
3. 同じ見方を広げる：**止まっている貸し借り（paused）を全チェーンで並べ、再開したら黒字になる清算の額を付ける**。
台帳に足すべき署名：Sovryn の Liquidate(address,address,bytes32,address,address,address,uint256,uint256,uint256,uint256)（宣言から計算。当たっているかは依頼の答え待ち）。

## 未確認・失敗・自分の誤り
- rsk の公開ノードは eth_getLogs を断った（64 区間とも）。fuse は昔のブロックを読めない。ethereum の Ooki は 33 頁中 26 頁が読めない。base の Swapper の依頼は 28 区間中 1 区間だけ。
- 道具の誤り：bZx の答えの項目の並びを最初は Ooki の形で Sovryn に当て、rsk の 91 件を誤った額で出した。並びを直して読み直した（上の数字は直した後）。
- 全テスト（04:46 の版）は 4,892 件が通り 1 件が落ちた（tests/test_fb_liq_aavefork_tbc2_1225.py の kinza。別の役の単位）。そのファイルだけ流し直すと 24 件とも通った。この回に足した 3 つのテストは通っている。足した後の全テストは流していない。
