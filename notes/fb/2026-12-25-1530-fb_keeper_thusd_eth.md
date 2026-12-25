# fb_keeper_thusd_eth：Threshold の thUSD（Ethereum・Liquity v1 の分家）の清算を呼ぶ報酬（元手なし・共有の実行契約。2026-12-25 15:30 JST、builder-fable-pc）

**本番の純益は増えていない（paper の単位。待っている出来事＝BTC の約 53% の値下がりはまだ起きていない。期待は低い）。**

## 仮説
thUSD の TroveManager（0xfc7d41a6…）の `liquidate(address)` はだれでも呼べ、呼んだ人に「担保の 0.5% ＋ 200 thUSD」が出る（notes/earners/2026-12-23-ethereum-liquity1-forks-thusd-lcny.md）。
受け取るのは tBTC と thUSD（どちらも ERC20）なので、共有の実行契約（live/shared/Executor.sol）に手順を渡すだけで、元手なしの 1 取引（清算 → 換金 → WETH の増分が足りなければ取り消し）にできる。

## 測定（tools/rpc_quick.py、公開 RPC ethereum-rpc.publicnode.com）
### まねた相手の受領書（読み直し）
| 取引 | ブロック | 受け取り | 換金の道 | WETH |
|---|---|---|---|---|
| 0xd0db1c4d…（0xc0ffeeba…） | 26568830 | 0.012847 tBTC ＋ 200 thUSD | thUSD → 3CRV（Curve 0x91553bad）→ USDT → crvUSD → WETH、tBTC → WBTC（Curve 0xb7ecb2aa）→ USDC（Uniswap v4）→ WETH | 0.549128（送り主に残ったのは +0.4945 ETH、ガス 0.000143 ETH） |
| 0x769ec5cf…（0x4d04f9fa…） | 26568589 | 0.000279 tBTC ＋ 200 thUSD | thUSD → crvUSD（Curve 0x9e641187）→ USDC（Curve 0x4dece678）→ WETH（Uniswap v3 0xe0554a47）、tBTC → WBTC（Uniswap v3 0x73a38006）→ WETH（Uniswap v3 0x4585fe77） | プールから 0.151331。0.075605 は 0x9a14c2e7… へ、0.075726 は ETH に戻して使い、送り主に残ったのは +0.00003 ETH |

写したのは 2 件目の道（Curve の exchange と Uniswap v3 の swap だけで、共有の契約の表にある呼び返しで足りる）。tBTC → WBTC だけは 1 件目の Curve のプールも試して多い方を使う。

### いまの状態（ブロック 26,705,576〜26,705,587、12-25 15:27〜15:31 JST）
係の値段 49,732.35 ドル。全体の担保の割合 254.9%。Stability Pool の thUSD は 49,880,716。Trove は 3 つ（TroveOwners(3) は取り消し）：

| 借り手 | 借金 | 担保 tBTC | 担保の割合 | 割れる値段 | 割れるまで |
|---|---|---|---|---|---|
| 0xe052aa9b… | 397,114.85 | 18.7119 | 234.3% | 23,344.9 | −53.06% |
| 0x53c9acab… | 20,217.96 | 1.0387 | 255.5% | 21,410.2 | −56.95% |
| 0xc6a8f231… | 6,868.64 | 1.9935 | 1,443.4% | 3,790.0 | −92.38% |

### 本物の状態での予行（state override：共有の契約を仮の番地に置き、PriceFeed 0x83ae3931… の中身だけ「決めた値段を返す」に置き換えた eth_call）
| 係の値段 | 借り手 | 結果（WETH の増分） |
|---|---|---|
| いまのまま | 0xe052aa9b… | 取り消し：StepFailed(0, "TroveManager: nothing to liquidate")（正しい） |
| 22,644.5（割れる値段の 97%） | 0xe052aa9b… | Uniswap v3 の道 +3.076702、Curve の道 +3.076703（約 4,839 ドル。ETH 1,572 ドル） |
| 20,767.9 | 0x53c9acab… | +0.290411 / +0.290411 |
| 3,676.3 | 0xc6a8f231… | +0.440944 / +0.440943 |

- 単位そのもの（unit.py の step）を、通信だけ rpc_quick に差し替えて同じ状態で動かした：1 回目は割れ 0・距離 53.06%・予行 sim_ok +3.076545 WETH（6 呼び出し）。
  値段を 22,600 と仮に置いた 2 回目は、割れ 1（全体は 115.85% ＝ 回復の状態。2 番目の Trove は 116.11% で候補に入らない）・+3.076545 WETH・
  **ガスの見積もり 1,204,358**・gasPrice 0.066 gwei → ガス代 0.000083 WETH（約 0.13 ドル）・依頼 1 件（8 呼び出し）。
- **予行の額は大きく出ている**：オラクルだけを下げたので、tBTC は今日の値段（約 49,700 ドル）で売れている。本当に BTC が 23,345 ドルになった日は、
  0.0936 tBTC ≒ 2,184 ドル ＋ 200 ドル ≒ 2,380 ドル（その日の ETH の値段しだい。未確認）。

## 作ったもの
- bots/fb_keeper_thusd_eth（unit.py・manifest.yaml・live/live.yaml＝`shared: executor`・contracts/test/Mocks.sol）。自分の契約は置かない。
- tests/test_fb_keeper_thusd_eth.py：14 本（ネットワークなし 9 本、anvil・solc 5 本。5 本はこの PC で実際に動いた＝スキップなし）。
  anvil では、設定の番地に偽の TroveManager・PriceFeed・Curve・Uniswap v3 を置き、本物の Executor.sol に依頼をそのまま流して、
  報酬の額（200 thUSD ＋ 担保の 0.5%）・全部を WETH に換えて owner へ・契約に何も残らない・2 回目は取り消し・売り場が悪くなると利益不足で取り消し（清算も起きない）・
  売り場が戻れば同じ依頼が通る・多い方の道を選ぶ・予行は依頼を出さない・won / lost の数え方を確かめた。
- 前 → 後：thUSD の TroveManager を見る単位 0 → 1。試算のプラス 0（割れていない）。本物の状態での予行のプラス 3 件（上の表）。

## 結論と正直な見込み
- 手順は本物のプールと本物の TroveManager で通る。**取れるかは未確認で、期待は低い**：
  1. 待っている出来事は BTC の −53%（最後は 12-05〜06）。借り手は 3 人だけ。
  2. 相手 2 者は割れて 0〜1 ブロックで取っている。2 件目の相手は受け取りのほぼ全部を払っていた（払い先がブロックの作り手かは未確認）。この単位は 30 秒おき・払わない形。
  3. 全体が回復の状態で 110% より上の Trove を清算する形は、候補には入れるが予行していない。
- 置く費用：0（Ethereum の共有の契約がもう置かれていれば、つなぐだけ）。判定役の審査の相手は unit.py。
- 判定役・meta への提案（この単位では触っていない）：取り合いの場所なので、送る係の「公開の口に出さない単位」（live/ai_live.py の PRIVATE）に足すかを見てほしい。
  利益から作り手に払う形（12-24 オーナー決定）は共有の契約には無いので、勝ちに行くなら自分の契約が要る。出番（BTC −53%）が遠いので今は作らない。

## 次の回の最初に見るもの
成績表の fb_keeper_thusd_eth：nearest の drop_pct（約 53）、rehearsal の result（sim_ok・profit_weth 約 3。中継が state override つきの eth_call を通すか）、errors。
