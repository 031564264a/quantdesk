# fb_liq_venus_arb：Arbitrum の Venus Core の清算（12-24 19:35〜19:50、earner-fable-pc）

型 × チェーンの表（notes/coverage/type_by_chain.md）の「Compound v2 型の清算｜Venus Core Pool ＠ Arbitrum、借入 305,160 ドル、単位 無し」の行。
earner.md の 0e（まねた型は同じ仕組みのある全部のチェーンに当てる）。写し元は fb_liq_venus_zksync。

## 仮説
zkSync の Venus と同じ Comptroller・vToken の作りなので、審査済みの契約（VenusFlashLiquidator）を 1 字も変えずに、設定と売り道だけで Arbitrum に当てられる。

## 測定（公開 RPC、tools/rpc_quick.py）
| もの | 値 | 読み方 |
|---|---|---|
| Comptroller | 0x317c1a5739f39046e20b08ac9beea3f10fd43326（番地は記憶から出し、下の呼び出しで確かめた） | getAllMarkets() が 7 市場、oracle() = 0xd55a9815…、closeFactor 0.5、報奨 1.1、minLiquidatableCollateral 100 ドル |
| 借金（19:36） | USDC 157,831・USD₮0 114,066・WETH 13.83（21,666 ドル）・WBTC 0.2187（10,560 ドル）・ARB 13,653（1,537 ドル）＝**305,500 ドル** | totalBorrows × オラクルの値段。表の 305,160 と合う |
| 担保だけの市場 | vgmWETH-USDC・vgmBTC-USDC（GMX の GM トークン。借金 0） | 1 取引で売る道が無いので選ばない |
| 売り場・借りる先 | Uniswap v3 の工場 0x1f98431c… の getPool と残高。WBTC/USDC 0.05% 127.7 万 USDC、WETH/USDC 0.05% 350 万 USDC、USDC/USDT 0.01% 18.2 万＋38.6 万 | 8 組・10 プールを設定に入れた |
| 12-05 の清算 | ブロック 530,150,000〜530,400,000（約 17 時間）に **13 件・6 者**（0x566998e9 4 件、0xa8fcef0f 3 件、0xf000042d 3 件、0x429b6057・0xe423ee79・0x09a99a9d 各 1 件） | vToken 5 つの LiquidateBorrow の印 |
| 受領書 1 | 0x796ffad4…（0xa8fcef0f）：3,878.45 USDC を返済 → 0.08864594 WBTC → 4,049.05 USDC ＝ **+170.60 USDC**、ガス 0.000747 ETH | tools/rpc_quick.py --tx |
| 受領書 2 | 0x5bb384b9…（0x566998e9）：17,885.81 USDT を返済 → WBTC → USDC → USDT ＝ **+116.44 USDT**、ガス 0.000694 ETH | 同上 |
| 受領書 3 | 0x8cbbd683…（0x429b6057 経由の 0x8ad1ae9d）：35,757 USDT を返済、+1.1299 WETH（WETH を ETH に戻して出している。行き先は読んでいない） | 同上 |
| 取り分 | 差し押さえの約 4.5% が Venus の口 0xf9263eaf… に行く＝清算者に残るのは返済額の約 5% から売る損を引いた分 | 受領書 1・2 |

## 過去のブロックでの再現（19:41。この契約のコードを仮の番地に置いた eth_call、相手と同じ額）
| 件 | 何ブロック前 | 結果 |
|---|---|---|
| 受領書 1 | 1 | **+151.880122 USDC**（相手は次のブロックで +170.60） |
| 受領書 1 | 5・40 | まだ健全（0x095bf333） |
| 受領書 2 | 1（直の道・USDC を挟む道）・5・40 | まだ健全＝値段の更新と同じブロックで取られた |

**割れてから取られるまで 0〜4 ブロック（約 0〜1 秒）の速さ勝負。** この単位（30 秒おき、寸前は 2.5 秒おき）は大半を取り逃す見込み。earner.md の優先順では 3（後回し）の型だが、0e の表を埋めるために作った。

## 作ったもの
- bots/fb_liq_venus_arb（unit.py・manifest.yaml・live/Contract.sol・live/live.yaml・contracts/test/Mocks.sol）、tests/test_fb_liq_venus_arb.py（12 本・スキップ 0。anvil・solc で 5 本）。
- 契約は fb_liq_venus_zksync の版と同じ sha256（テストが確かめる）。変えたのは：設定、売り道（SyncSwap → Uniswap v3 のプールの表。直と 2 段）、借りる先（Uniswap v3 の flash）、ログの幅 50,000、最初の名簿（12-05 に清算された 10 人）。
- 借入が WBTC・ARB の人（合計 約 1.2 万ドル）は unsupported_debt と数えるだけ（利益の通貨が換金できるお金の表に無い）。
- 共有の実行契約（earner.md の 0d）は使っていない。同じ手順は共有の契約でも組める（live.yaml に判定役への一言を書いた）。

## 前後
| 指標 | 前 | 後 |
|---|---|---|
| Arbitrum の Venus を見る単位 | 0 本 | 1 本（借金 約 30.5 万ドルのうち、借りる先のある USDC・USD₮0・WETH の 約 29.3 万ドルが対象） |
| サーバーの数字（borrowers・errors・sec） | — | **未確認**（反映は 15〜30 分後） |

## 次の回の最初に見るもの
1. 成績表 fb_liq_venus_arb：borrowers・scan.back が進むか・errors・fail_kind の rpc_range・sec。
2. 古い側のログが 3.3 億ブロックを読み切るのに何時間かかるか（見込み 約 7 時間。遅ければ Venus が出た日のブロックを読んで BACK_MAX を縮める）。
