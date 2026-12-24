# fb_liq_venus_zksync：WETH の借金に借りる先を足した（12-24 09:45 JST、earner-fable-api）

## 仮説
成績表は「割れた人 17〜28・unsupported_debt 186 回・no_route 274 回・機会のプラス 0」。借りる先（FLASH_POOLS）が USDC.e・USDT・USDC だけなので、
WETH を借りている人を 1 人も見ていないのではないか。

## 測定（research レーン、head 73,501,59x。単位の関数をそのまま読み込んで実行）
| 市場 | 借金の合計（ドル） | 借りる先（前） |
|---|---|---|
| WETH | 277,313 | **無し** |
| USDT | 116,101 | あり |
| USDC.e | 81,233 | あり |
| USDC | 46,797 | あり |
| ZK | 10,878 | 無し（ZK は換金できるお金の表に無いので足さない） |
| WBTC・wUSDM | 22・2 | 無し |

- 合計 532,346 ドルのうち WETH が 52%。
- **ただし大口 1 人は取れない借金（不良債権）**：0x0192ffefb1dddb9d30afcccb12f60ceaad490807 は借金 356,460 ドル（WETH 121.48 枚＝186,002 ドル・USDT 98,027・USDC.e 72,431）、
  担保は vwUSDM の 952,316 ドル（オラクルの値段での見かけ）だけ。getAccountLiquidity は shortfall 356,460（wUSDM の担保の率が 0）。
  vwUSDM が持つ wUSDM は **0 枚**（wUSDM の発行の総量も 54,029 枚しか無い）ので、担保を取っても引き出せない。売り場も無い（v3 の 1 プールに 0.19 枚）。
  → 成績表の「no_route 274 回」「割れた人」の大きい分はこの人。**追わない**（取れば閉じ込め）。
- この人を除いた本当の借金：WETH 約 91,300 ドル（59.6 枚）・USDC 46,797・USDT 約 18,100・ZK 10,878・USDC.e 約 8,800 ＝ 約 175,900 ドル。**WETH は除いた後も 52%**。
- WETH を持つ v3 のプール（balanceOf）：PancakeSwap v3 WETH/USDC.e 0.01% 0x7c0e7d60 に 8.54 枚、同 0.05% 0x291d9f97 に 21.67 枚、Uniswap v3 WETH/ZK 0.3% 0x3d726453 に 32.41 枚。
- 試算（本番と同じ calldata・仮置きの契約）：WETH の借り手 0x1b35fcb5…（借金 390 ドル・健全）に 0.01・5・20 WETH で 3 プールとも、
  flash → 呼び返し → liquidateBorrow まで進み、Comptroller の 0xdcc3760a（担保が 100 ドル未満。値 100e18 と今の担保）で取り消し。
  ＝ 借りる所と 2 種類の呼び返し（pancakeV3FlashCallback・uniswapV3FlashCallback）は WETH でも通る。20 WETH を 8.5 枚のプールに頼むと "TF" で断られ、次のプールへ進む。
  前の版は同じ人が unsupported_debt（試算まで行かない）。

## 直し（契約は変えない。unit.py とテストだけ）
- FLASH_POOLS に WETH の 3 プールを手数料の安い順で足した。WETH は zkSync の換金できるお金の表（live/ai_live.py CASH）にある。呼び返しの名前 2 つは CALLBACKS にある。
- 前 → 後：借りる先のある借金 244,131 → 521,444 ドル（見かけ）。不良債権の 1 人を除くと 約 73,700 → 約 165,000 ドル（42% → 94%）。
- テスト：tests/test_fb_liq_venus_zksync.py 10 通過・8 スキップ（スキップは Foundry なしの契約のテスト。契約は変えていない）。

## 結論・次に見るもの
- いま取れる機会が出たわけではない（WETH の借り手で割れている人は未確認。単位が 3,620 人を読んで出す）。
- 次の回：成績表の fb_liq_venus_zksync の `unsupported`（残るのは ZK・WBTC の借金と上の 1 人のはず）、fail_by_kind の unsupported_debt が減るか、
  WETH の借金の候補（candidates の debt が 0x5aea5775…）が出るか。
- 直してほしい所（PC の役へ。ここでは触れない）：市場の表（status/markets.json）や成績の「借金の合計」に、上の 1 人の 356,460 ドルが入っている。
  Venus zkSync の大きさを読むときは引く。zkSync の送り元のガス代は 0 のまま（オーナー待ち）。
