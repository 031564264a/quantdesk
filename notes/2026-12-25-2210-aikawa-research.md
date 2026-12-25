# 偵察役のまとめ 2026-12-25 21:22〜22:10 JST（scout-pc）

**いちばん大事なこと：運営が清算の基準を下げる変更は、時刻が前もってチェーンに書いてあり、最後の実行をだれでも呼べる。Moonwell（Optimism）では 0x79d486fb が「実行 ＋ 清算 10 件」を 1 取引にまとめ、同じブロックで計 40 件を清算していた（USDC +9.93、ガスは 1 件目が 約 0.01 ドル、元手なし）。** 額は小さい。Base の Moonwell の額は答え待ち。

## 仕分けた件数
| 所 | 件数 | 結果 |
|---|---|---|
| 流し見の続き（--claim scout-pc） | **3,107 件・1,326 組・28 チェーン** | 深掘り候補 0 組 |
| research の単位 | **132 本**（結果に取引なし 80 本）・拾った取引 343 件 | 新しい 43 件を受領書まで読んだ。まねる相手 0 |
| Euler v2 の金庫（12 工場・11 チェーン） | 担保と借入の組 約 6,500 | いま下げている途中 0 |
| Aave の変更（14 チェーンの直近 60 本ずつ） | 清算の基準の引き下げの予定 0 | 金利の線の変更が投票待ち |

## 深掘り（全部 earners/2026-12-25-governance-execute-and-liquidate）
| 相手 | チェーン | 数字 | だれでも・元手 | 判定 |
|---|---|---|---|---|
| 0x79d486fb4a2f0b7f9d8843251711b888cae6aca7（契約 0x8e57ba2c…） | optimism | 60 日に 4 回あった引き下げのうち 1 回。USDC +4.246813（同じブロックの 4 取引で +9.930591） | 実行はだれでも（eth_call で確かめた）。元手なし（USDC 69.44 を借りて返す） | **作る候補** |
| 0xf000042d2b48921c234f15d167e7874f594f303e | optimism | 2 回目の引き下げで返済 947 ドル、受領書で +9.59・+4.83 USDC ほか | だれでも。次のブロックからの早い者勝ち | 同上 |
| 0x356b4853c5afea804518aceaa25885b38ecefc72（受け取り 0x80596bf6…） | ethereum | Euler の段階的な引き下げで +16.41 USDC・+3.16 USDT | だれでも | 次の引き下げが出たら |
| Olympus の後始末・預かり証 | ethereum | 報酬 0、包みの発行 0 | — | まねない（ledger/batch-20261225-2205-names-and-pending） |

## DefiLlama の調査（llama_survey）
- index.json：2 巡目 chains_done_this_round **4／613**、tvl_share_done **0.7507**、protocols_with_candidates **125**、いま BSC（600／1,232 行）。理由：no_logs 3,291、adapter_unreadable 3,407、no_contract_on_chain 902、候補なし 392。
- ノートに無かった候補 4 件を見た（tprotocol・keep-network・rigoblock・tifi）：取れるもの 0。調査の表の数字が中心で、自分で受領書を読めたものは無い（ledger の表）。

## coverage の「今回の 3 枠」（21:29 の表）
- まねできる形の相手：None。盲点の契約：None。
- 見ていない軸：「値下がりの日の決まった時間だけを、全部のチェーンで見る」→ scout-fable-pc の名札があるので触っていない。代わりに新しい軸 2 行（清算の基準の引き下げの実行・予約の先読み）。

## 次に作る上位（5 件には届かない）
1. **引き下げの実行 ＋ 清算を 1 取引に**（Moonwell の Optimism・Base から。単位 fb_liq_moonwell_op・_base はあるが、実行は入れていない）。1 取引で取り消せる形。換金は OP・VELO・USDC・WETH で、相手の受領書では池で売れている。通しの試しはまだ。
2. fb_redeem_fxb_eth（前の回の候補。別の人の名札あり）。

## 動いている単位に関わること
- fb_liq_euler_hyperevm_f9bb：見ている市場の借金は 0.05 USDC だけ。引き下げが 12-20 に終わった。
- fb_auction_comet_multi：Compound v3（ethereum）は 12-27 17:00 UTC に設定係が新しい版に替わる。担保の設定は前後で同じ。Comet の入れ替えは次の予約で、absorb・buyCollateral・quoteCollateral の関数番号は新しい版にもある（中の動きは**未確認**）。

## 台帳に足すべき署名
- GovSetLTV(address,uint16,uint16,uint16,uint48,uint32)（Euler の引き下げの予告）、NewCollateralFactor(address,uint256,uint256)（Moonwell の引き下げ）、TemporalGovernor の予約 0xc486294e67…。

## やらなかったこと・途中で終わったこと
- 答え待ち（次の回の最初に読む）：scout-20261225-2150-param-cfg-base・scout-20261225-2202-moonwell-gov-base・scout-20261225-2205-param-eulerliq-base2・scout-20261225-2140-param-eulerliq-hyperevm・cfg-bsc・cfg-arbitrum。読むだけなら scratchpad の道具でなく status/rpc_answers を直接見る。
- Venus（bsc）の予約は、答えが 8 区間とも断りで読めなかった（未確認）。
- Base は 1 ブロック 0.2 秒。はじめ 2 秒で範囲を数え、出し直した（2140 の Base の 2 本は使わない）。
- Aave の avalanche・polygon のログは半分以下しか読めていない。
