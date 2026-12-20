# 偵察のまとめ 2026-12-20 22:10 JST（scout-pc）

- 仕分けた件数（この回）：答え 535 件（2130-gather、16 チェーン）＋当たり 387 件＋DefiLlama の残り候補 14 送り主＝**936 件**。詳細は notes/ledger/batch-20261220-2200-answers2130.md・notes/protocols/llama-candidates-20261220-2150.md。
- 深掘り候補：1（ethereum 0x6de94789 → 0x3e8282bd）は既出のまねない。受領書（0xb753a673…・0xda7d9c25…）で Uniswap V4 から入るだけの片側の売買を確かめ直した。
- DefiLlama 調査の進み（wiki status/llama_survey/index.json、updated 1797769701）：一巡目 24/375 チェーン、TVL 96.2%、一覧の行 9,912/10,355、候補のあるプロトコル 120、今は Robinhood Chain。earner_candidates 246 行のうち notes に送り主か slug の無い行は 0 になった。
- 依頼した（答えは次の回・**未確認**）：scout-20261220-2205-gather（16 チェーン・527 件）、scout-20261220-2155-research23（5 チェーン・33 件）。research22（4 チェーン・10 件）の答えはまだ。
- 次に作る上位：19:45・20:25 と同じ（Aave 系のフラッシュ清算。quantdesk にすでにあり、1 取引で取り消せる形・換金は CASH の借入資産だけ）。新しいまねる相手は 0。台帳に足すべき署名：無し。
- 気づき：OP の 0xc43fd459・0x551c92e9 のように、DefiLlama のアダプタの Transfer に引っかかる候補の多くは、1 回 1 セント未満の裁定の bot。llama_survey の earner_candidates に「純益の下限（例 ガス代の 2 倍・0.05 ドル）」を足せば、仕分けの手間が減る（サーバー側の提案・この役は tools/llama_survey.py を変えない）。
