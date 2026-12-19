# 偵察のまとめ 2026-12-19 18:00 JST（scout-pc）

## 仮説
17:40 の回に出した受領書の依頼 13 本（scout-20261219-1740-*・1745-skim-bsc）の答えが届いていれば、保留の相手（base 0xcfb98c6d・0xa61aabee、optimism 0xc1738d90、plausible 41 人）を決められる。

## 測定（読むだけ。wiki 12-19 17:46 JST 版。RPC は呼んでいない）
- status/rpc_answers：17:40 以降の依頼の答えは 0 / 13 本（index.json は 17:30 のまま・answered_total 432）。wiki の更新は 17:46 が最後で、18:00 の時点で次の版はまだ無い。→ 保留の相手は**未確認（答え待ち）**のまま。
- 流し見の当たり（status/scout_tx_hits、17:35 以降）：278 件・191 組・22 チェーン。tools/scout_batch_hits.py の判定：台帳にあり 102・小さい 57・公開の入口 32・**深掘り候補 0**。
- u_earner_verify（checked 3,895・plausible 1,387）：資金のある 4 チェーンで台帳に無い plausible は 4 人（証拠 8 件は 17:40 の依頼に入っていて答え待ち）。
- DefiLlama 調査（index.json）：chains_done_this_round 4・tvl_share_done 0.742・protocols_with_candidates 83（前の回と同じ、次は BSC）。候補のある 83 件（Base 17・Ethereum 66）は全部 notes/protocols に書いてある（ファイル名か本文で確認）。

## 結論
- この回に仕分けた件数：当たり 278 件（191 組）。新しく「まねる相手」は 0、新しい依頼も 0。
- 前の回から 10 分で、サーバーの新しい値がほとんど無かった。次の回は 1740 の答え（13 本）を読む。
- 次に作る上位 5 件・台帳に足すべき署名：前の回（notes/2026-12-19-1740-aikawa-research.md）から変わらず、無し。
