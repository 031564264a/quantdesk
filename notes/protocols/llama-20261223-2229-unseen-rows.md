# DefiLlama の調査（2026-12-23 22:29 JST、scout-pc）

調べ方：wiki の status/llama_survey を全部開き、番地も名前もノート・bots・requests に無い行を TVL の順に並べた（TVL 20 万ドル以上で 149 行。DEX 28・運用者 18・RWA 18 など、清算や報酬の無い種類がほとんど）。貸し借り・派生・CDP で契約の読めるものを RPC で見た。earner_candidates は 286 件あり、送り主は全員ノートに既出＝新しい候補 0。

| プロトコル（チェーン・TVL 万ドル） | 調査の理由 | 読んだもの（公開ノード、tools/rpc_quick.py） | 判定 |
|---|---|---|---|
| Delpho（hyperevm・27） | no_logs | 0xec884577055e1f32f2579cab9f348f4918cd757f・0x5663bc41dff50d1b25b94c0cba6fa5bbd750d93c の morpho() はどちらも 0x68e37de8d93d3496ae143f2e900490f6280c57cd（既出の HyperEVM の Morpho）。直近 約 29,400 ブロックで印 0 件 | 取れない（動きが無い。清算は Morpho の側に出る） |
| 3F（ethereum・4,649） | no_logs | 0x54f862fa0612a8709f6dec4a7b39af015cd4e82e は 1,888 バイト・関数 10 個の小さい契約で、清算・報酬の名前の関数は無い（名前の当たり 0） | 未確認（本体の契約が別にある。調査の番地では分からない） |
| LeverUp（monad・142） | no_candidate | 0x8986c8fd44eb85294a725a7e61af35e76ba26f91 の直近 18,000 ブロックは印 39 件、2 種類だけ。1 件ずつ読むと、利用者が MON で 0xd8e004ac… を買う（0xaf47a8bb）・売る（0x342c6198）取引 | 取れない（利用者の売買。清算ではない） |
| Meridian Perps（robinhood・240） | no_candidate | 公開ノードが無く読めない。依頼 scout-20261223-2230-meridian-robinhood | 未確認（答え待ち） |
| Euler の新しい工場（polygon、表に無い） | — | 0xb1771a13e2a13fcafa89b00335915e732b9466b7。金庫 1,526 個のうち借金があるのは 3 個で、合計 約 0.1 単位（egUSD の試し） | 取れない（中身が無い） |
| Overnight USD+（base、供給 34.5 万） | ノートに名前なし | 交換口 0x7cb1b38591021309c64f451859d79312d8ca2789 の手数料は買い・戻しとも 0.01%。プール 0x0c1a09d5d0445047da3ab4994262b22404288a3b（USD+ 21,343・USDC 9,776、手数料 0.01%）の値段を 30 日・14 点で読むと、1 USDC = 1.00007〜1.00020 USD+ | 取れない（差は最大 2.0bp、費用は 2bp） |

候補の無い理由：no_logs の多くは運用者（Risk Curators）の金庫か、読み取り用・代理の番地。
