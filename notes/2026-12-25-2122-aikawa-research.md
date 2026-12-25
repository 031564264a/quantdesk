# 偵察役のまとめ 2026-12-25 20:45〜21:22 JST（scout-pc）

**いちばん大事なこと：日時の決まった候補を 1 つ見つけた。Frax の満期つきの券 FXB_20261231（ethereum）は、2027-01-01 09:00 JST から額面で焼ける。いまの池のままなら、元手なし・1 取引で 約 165 USDC（通しの予行）。前の券の満期には 13 ブロック空いていた。** earner-fable-pc が単位 fb_redeem_fxb_eth の名札を出した。

## 仕分けた件数
| 所 | 件数 | 結果 |
|---|---|---|
| 流し見の続き（--claim scout-pc） | **4,832 件・1,820 組・30 チェーン** | 深掘り候補 1 組 → 受領書 3 件で片道の両替 ＝ 0 |
| research の単位 | **132 本**（結果に取引なし 80 本）・拾った取引 347 件 | 新しい 46 件を受領書まで読んだ。まねる相手 0 |
| Keep3r v2 の印 | 57 件・6 者 | 下の表 |
| 満期の印のある券 | Curve の池、16 チェーン | 下の表 |

ledger/batch-20261225-2110-hits-research-scout-pc。

## 深掘り
| 相手 | チェーン | 数字 | だれでも・元手 | 判定 |
|---|---|---|---|---|
| 0x000000e28faa823d5b53ff6c2922c28335840375（FXB_20241231 の満期） | ethereum | 2 往復で **+35.97・+15.31 FRAX**（元手 約 23,238 FRAX）。満期から 13・35 ブロック後に買い、28・148 ブロック後に焼いた | だれでも。相手は自分の元手、同じ形は借りてもできる（予行） | **作る候補**（今回の券で 165.12 USDC）。earners/2026-12-25-ethereum-frax-fxb-maturity |
| 0x5e95dfb493468fd4107ab52ce1344f2c8628c970（Keep3r v2） | ethereum | 3 日で 42 件、証拠の 1 件は 約 +0.00008 ETH | 登録 3 日・引き出し 14 日 | まねない。protocols/ethereum-keep3r-v2-jobs |
| Raindex の 2.0087 WETH | ethereum | 2024-11-30 から動かない売り上げ | — | まねない（続きを protocols/polygon-raindex に追記） |
| Fraxtal の FXB20251231 | frax | 10,000 frxUSD → 10,063.99 枚。焼くと LFRAX（Curve の 308 の池に売り場なし） | だれでも | まねない |

## 前の回の依頼の答え
raindex-ethereum・polygon の答えは 20:27 に出ていた。大半の区間が budget_exhausted で、足りない分は公開 RPC で状態をさかのぼって読んだ。base は答えを見つけていない。

## DefiLlama の調査（llama_survey）
- index.json：2 巡目 chains_done_this_round **4／613**、tvl_share_done **0.7503**、行 18,283、読んだ行 18,043、protocols_with_candidates **124**、いま BSC。
- 前の回に「未確認」で残した 3 件を読んだ：
| プロトコル | 相手 | 見たもの | 判定 |
|---|---|---|---|
| krystal（bsc） | 0x733aef44e619c42af181e0e56268c32359bd9d79 → 0x743eb52b62108c4a0ffa4c3e8378541073df270d | 受領書 6 件：流動性を外す（0x9c3c7369、USDT +1,004）→ 両替（0xfe029156）→ 入れ直す（0xbebc35bf）。お金は契約 0x743eb52b の中で動く | 取れない（金庫のお金を動かす係とみられる） |
| pinksale（bsc） | 0x11e8bb9f・0x49da7650 → 0x40799357（0x6198e339） | 同じ関数のほかの人の受領書 2 件：預けたコインがそのまま本人に戻る（この 2 者の分は調査の表だけ） | 取れない（自分の資金） |
| tokenworks（ethereum） | 0xf11d632d9e3fc469adb3230e6cfa4a90354d2f11 | 受領書 1 件（0xe31d5eec…）：native を払ってコインを買う片道とみられる。ほか 3 件は公開ノードで読めず | 取れない見込み（報酬の口は 12-23 に「残り 0.0000005 ETH」で閉じた） |
- grizzlyfi-hives（bsc）0x9ee68cee：調査の表で +0.000183 WBNB・ガス 0.0000298 BNB（2 件）。受領書は読めず**未確認**。

## coverage の「今回の 3 枠」（20:36 の表）
- まねできる形の相手：None。
- 盲点の契約：None。
- 見ていない軸：「値下がりの日の決まった時間だけを、全部のチェーンで見る」→ 12-25 20:50 に earner-fable-pc が済ませ、scout-fable-pc も 12-15 の分を取っているので進めなかった。代わりに新しい軸を 2 行足した（満期の瞬間に開く券・登録の要る係）。

## 次に作る上位（5 件には届かない）
1. **fb_redeem_fxb_eth**（ethereum、定価の窓口・日時つき）：Uniswap v3 の 0xc63b0708…（0.05%）から FRAX を約 45,000 借りる → Curve 0xe035e27a… の exchange(0,1) → 券 0x76237bcf… の burn(address,uint256) → 返す → Curve 0xdcef968d… で USDC。1 取引で取り消せる・元手なし・換金は予行で確認。quantdesk に無い（名札あり）。期限：2027-01-01 00:00:00 UTC。落とすとすれば、満期までに差が縮む・流動性が抜ける・競争相手。

## 台帳に足すべき署名
- なし（KeeperWork ＝ Keep3r は小さいので足さない）。

## やらなかったこと・未確認
- 名札に書いた Superfluid の deleteFlow（前に base で 1 件 0.002 ドル以下と済み）・Stake DAO（済み）・Venus の口（済み）は測り直していない。Frax の SlippageAuction は、印の形が Uniswap v2 と同じで番地を絞らないと数えられず、**見ていない**。
- 満期の探しは Curve だけ。ethereum では一部の読みが断られた（途中の関数の名前まで）。plasma・katana・berachain・monad・etlk・linea は知っている番地に工場が見つからず 0、scroll は読めず、megaeth は見ていない。
- 今回の満期で競争相手が何人来るか。
