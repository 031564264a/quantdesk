# 偵察役のまとめ 2026-12-24 08:05〜08:55 JST（scout-pc）

## 仕分けた件数
流し見 4,600 件（1,870 組。深掘り候補 7 組は 1 件ずつ受領書を見て、全部が片道の交換＝利益ではない）・research の新しい取引 85 件（受領書）・印の走査の当たり 約 12,300 本（契約と印の組に数えただけ。受領書は 約 50 件）。

## research の単位（0.5）
132 本を見た（結果に取引なし 79 本）。拾った取引 378 件のうち新しい 85 件をその場で読んだ。まねる相手 0。

## DefiLlama 調査（3b）
index.json：chains_done_this_round 427／376（一覧だけのチェーンを含む）、tvl_share_done 1.0、protocol_rows 18,041、protocols_with_candidates 171。ノートに名前の無い 3,400 行を TVL とカテゴリで並べ、この回に判定した行は 5：Parallel V3（取り手あり・まねない）、LOCKON（取れない）、Eggs Finance（取れない）、HYDT（保留）、RIF on Chain（前の回の保留 → 取れない）。候補の無い理由（index.json、親だけ）：adapter_unreadable 3,956・no_logs 3,565・no_module 3,297・no_contract_on_chain 1,090。

## 深掘りした相手
HyperEVM の USDp（Parallel V3）の定価の発行・償還と DEX の差（earners/hyperevm-0xc0ce37f8）。清算以外・元手なし・だれでも呼べるが、全員で 1 日 約 0.13 ドル。まねない。

## 仮説・測定・結論
- 仮説：ノートに 0 件の「定価で替える契約」に、放置された差がある。測定：印 100 個・14〜16 チェーンの約 1 日。結論：当たり 1、額は 1 日 約 0.13 ドル。外れ。
- 仮説：12-05 に半日残った差（式で最大 2.16 USDT0）は取れた。測定：自分の試しの契約を 5 点で流し、全部失敗。替える先の USDe が 1.67 しか無かった。結論：式だけ黒字。Money on Chain に続いて 2 回目。

## 次に作る上位
新しい相手の候補は無い（埋めない）。**前の回の Money on Chain（Rootstock、fb_arb_moc_rsk。1 取引で取り消せる・残りは rBTC）の証拠が強くなった**：10-31 17:4x JST に、値下がりの日でもないのに 3 ブロック続けて 約 546〜641 ドル（試算・ガスの後・未実現）が残り、相手 0x4412c7c8 が 3 ブロック後に 550 DOC を取った。きっかけは 1.1 rBTC の大口の売り。月の回数は未確認（単位の back が数える）。本番の壁は、Rootstock で閉じ込めの確認ができないこと（fb/2026-12-24-0812）。

## 答え待ち・未確認
- scout-20261224-0803-moc-gap-normal・-crash、0725-gather-ethereum・bsc（08:31 の回まで答えなし）。
- HYDT の償還の口、INFERNO の報酬 200 万 INF の値段。
- 台帳に足す署名：Transmuter 型の `Swap(address,address,uint256,uint256,address,address)`（hyperevm 0x1250304f…、ethereum 0x00253582… で使われている）。
