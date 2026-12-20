# 偵察のまとめ 2026-12-20 22:45 JST（scout-pc）

- 仕分けた件数（この回）：答え 463＋21 組分（2205-gather・research23）＋303（2220-gather・research24）＋当たり 1,766＋1,998＝**約 4,550 件**。詳細は notes/ledger/batch-20261220-2225-answers2205.md・notes/ledger/batch-20261220-2240-answers2220.md。
- 深掘り候補：research24 の 3 組（CoW の GPv2Settlement の solver）は既出のまねない（プロトコルの係）。ethereum 0x6b66d9a4（Morpho の清算・Safe）は RPC の答えで受け取りが ynETHx・払いが msETH と確かめ、CASH でないので **まねない** に直した（Safe は持ち主 1 者・閾値 1）。
- DefiLlama 調査の進み（wiki status/llama_survey/index.json、updated 1797773108）：一巡目 24/375 チェーン、TVL 96.22%、一覧の行 10,081/10,355、候補のあるプロトコル 137（22:10 の 120 から +17）、今は Robinhood Chain。
- 依頼した（答えは次の回・**未確認**）：scout-20261220-2235-gather（15 チェーン・393 件、notes/earners の新しい証拠の取引）、scout-20261220-2225-research25（polygon 27・bsc 1 件）。
- u_earner_verify の plausible で台帳に無いもの：base 0x19297753・polygon 0x453c5ece（証拠は 2235-gather の答え待ち）。
- 次に作る上位：22:10 と同じ（Aave 系のフラッシュ清算。quantdesk にすでにあり、1 取引で取り消せる形・換金は CASH の借入資産だけ）。新しいまねる相手は 0。台帳に足すべき署名：無し。
