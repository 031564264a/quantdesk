# 偵察 16:30：まとめ仕分けに「公開の入口の利用者」を足す（tools/scout_batch_classify.py）

- 仮説：16:45 のまとめの提案どおり、公開のルーター・入口宛ての送り主を先に落とせば、値段待ち（u_earner_verify に回す）の行が減り、深掘りの手間が減る。
- 変更：呼び出し先が PUBLIC_ENTRY（notes/2026-12-18-1525・1645-aikawa-research.md で測って公開の入口と分かった 12 件、先頭 10 文字で照合）か、
  その回の答えで 5 者以上の送り主がそれぞれ 2 回以下しか呼ばない呼び出し先なら「まねない（公開の入口の利用者）」。
- 測定（同じ入力：wiki status/rpc_answers の answered_at 2026-12-18 以降、答え 33 件・取引 163 件・149 組）：
  - 前：値段待ち（swap）74、値段待ち（未知トークン）18、まねない（増えない）56、まねない（差し引きマイナス）1
  - 後：値段待ち（swap）43、値段待ち（未知トークン）18、まねない（公開の入口の利用者）31、まねない（増えない）56、まねない（差し引きマイナス）1
- 結論：値段待ち（swap）が 74 → 43 組（−42%）。深掘り候補は前後とも 0（落としたのは swap だけ）。
- この回の残り：16:18 に出した 55 依頼（4,274 件）の答えはまだ wiki に無い（wiki の最終更新 16:15）。gather の --dry は「未依頼 0 件」。
  DefiLlama の Ethereum の候補 74 行（36 プロトコル）は送り主まで全部ノート済み（Derive の 0xf5a7a0ec は公開の入口 0x278d858f の利用者）。u_earner_verify の plausible_evented 9 件もノート・bot 済み（base 0xb28ffbd2 は bots/fb_liq_comp2_base_fd68）。
- 次の回：答えが来たら `PYTHONUTF8=1 python tools/scout_batch_classify.py --since "2026-12-18 16:2" --out notes/ledger/batch-<日付-時刻>.md`。
