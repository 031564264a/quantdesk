# 調査（あいかわさんの漏斗）12-18 16:45 JST（Opus・定期・PC、scout-pc）

入力：wiki status/tx_skim.json（15:58 JST）・event_ledger.json（15:53 JST）・scout_tx_hits/2026-12-18.jsonl（203 件、16:15 頃に出始めた）・runner.scoreboard.json（u_earner_verify 累計）・llama_survey/index.json・rpc_answers/（wiki 16:15 JST）。

## 仮説
1. 16:10 の指示（1 回数千件）は、ノート・wiki にある「まだ依頼していない証拠の取引」を全部チェーンごとにまとめれば、1 回で数千件の受領書を頼める。
2. 流し見の当たり（scout_tx_hits）に、台帳に無い送り主で、回数が多くプラスのものがある。

## 測定
- まとめ集め：tools/scout_batch_gather.py（新規・読むだけ・RPC は呼ばない）で、tx_skim の evidence_tx・event_ledger の top と flash_borrowers・scout_tx_hits・llama_survey・notes/{earners,ledger,protocols} の 64 桁の値のうち、requests/rpc/*.json に無いものを数えた。
  - 1 回目（16:30）：**4,049 件 → 47 依頼**（`scout-20261218-1630-gather-*`：bsc 1,147・polygon 424・ethereum 391・base 372・avalanche 285・arbitrum 230・optimism 211・sonic 130 ほか）。ほとんど（3,9xx）が notes の証拠の取引。
  - 2 回目（16:40、scout_tx_hits を足した）：**225 件 → 8 依頼**（`scout-20261218-1640-hits-*`：ethereum 101・bsc 93・gnosis 15・base 8 ほか）。
- scout_tx_hits（読んだ値。サーバーの推定 net_usd）：203 件、チェーン ethereum 99・bsc 74・gnosis 15・base 8・monad 4・celo 2・ink 1。送り主×呼び出し先 161 組、うち送り主が notes/ledger・notes/earners に無いもの 60 組・62 取引。
  - 呼び出し先の多い順：ethereum 0x51c72848（31 件、関数 0x771d503f）・0x278d858f（16）・0xeff6cb8b（12）、bsc 0x278d858f（11）・0xe7595821（9）・0xf09bef60（8）。どれもルーター・公開の入口で、送り主は毎回ちがう（1 組 1〜2 回）。
  - 新しい送り主の上位：ethereum 0xd068fc52→0x6131b5fa 23.3 ドル 1 回、bsc 0xfae3d896・0x4197849f→0xf09bef60 9.5・8.4 ドル、bsc 0xea249139・0x68b2b6e3→0x14669d5e 9.2・9.0 ドル。すべて 1 回きり。
- event_ledger の資金のあるチェーン（base・arbitrum・polygon・optimism・ink）の清算の源：送り主はすべて既存のノート（notes/ledger/base-0xedc817a2.md、notes/fb の Moonwell・Morpho）にある＝新しいものなし。
- DefiLlama：index.json は protocol_rows 300／1,770・protocols_with_candidates 36・chains_done_this_round 0／374・tvl_share_done 0.0（current Ethereum）。15:40 からの新しい候補は 10 件ふえたが、llama_survey/ の中に取引ハッシュは 0 件（候補の証拠の取引が出ていない）。

## 結論
- 仮説 1：**依頼は出せた（4,274 件・55 依頼）。答えは未確認（次の回に tools/scout_batch_classify.py で仕分ける）。** 16:15 の回の 459 件（25 依頼）も wiki 16:15 の時点で答え無し。
- 仮説 2：**否定寄り（受領書は未確認）**。当たりは 1 組 1〜2 回の公開ルーター利用者の片側の売り買いで、まねる対象の「何日も・何回も」の形ではない。台帳の行は作らない（答えの仕分けで swap と出たら「まねない（ルーター利用者）」にまとめる）。
- この回に仕分けた件数：scout_tx_hits 203 件・event_ledger の資金チェーンの清算の源 10 組（受領書での仕分けは 0 件、答え待ち）。

## 次に作る上位 5（16:00 から変えない）
1. Base Aave v3／Seamless の遅い清算 2. fb_arb_cycle_base_8a7c に ALTBC 型の Swap 3. Optimism 0x860481e3 4. Ink 0xb143f6ca 5. Base Morpho の直接清算。

## 台帳・採点への提案（コードは触っていない）
1. llama_survey の earner_candidates に証拠の取引ハッシュを入れる（今は 0 件で、受領書を頼めない）。
2. scout_tx_hits は公開ルーター（0x278d858f・0x51c72848・0x66a9893c・0xe7595821 など）宛てを印付けすると、当たりの 6 割以上が先に落とせる。
