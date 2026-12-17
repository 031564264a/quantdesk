# 12-18 01:20 あいかわさんと同じ方法での稼ぎ手調査（定期実行）

**結論：新しい清算契約・受け口の利用者が 2 件（Arbitrum 0x68b570cd、Manta 0x2a6b8052）。どちらも 1 件 0.5 ドル級で、quantdesk の既存の形（liq_flash_l2）で覆える。新しく作るものは無い。** 上位 5 の順番は 00:30 の回から変えない。

## 仮説
1. 00:30 の回の後の表の更新（wiki status/markets.json、12-17 16:15 UTC＝12-18 01:15 JST のコミット、77 市場・17 チェーン）に、notes・bots にまだ無い清算者がいる。

## 測定
- **サーバー測定（wiki status/markets.json）**：net_usd 0.03 ドル超の証拠で、liquidator 欄の先頭 10 文字が notes・bots・agents に無いもの **2 件**。
  - arbitrum 0x68b570cd…（aave_arbitrum、+0.49 ドル×2、same_block、Morpho フラッシュ＋v3 換金）。呼び出し先は既知の 0x8ad1ae9d（受け口・ルーター型）→ notes/earners/2026-12-18-arbitrum-0x68b570cd.md
  - manta 0x2a6b8052…（aave_auto_manta_0x2f9bb7、+0.55 ドル、>300s、Uniswap v3 フラッシュ 2 つ）→ notes/earners/2026-12-18-manta-0x2a6b8052.md
- 送信者だけ新しいもの 13 件（aave_ethereum 0xe028d5bf の +417.94・+172.30（清算契約 0x39a4fda0 は既知、同じブロック・フラッシュ）、morpho_ethereum 2 件 +7.72・+5.19、aave_polygon +1.50、mantle 2、soneium・bob・bsc・manta 各 1 など）。清算契約は既知なので別ノートにしない。
- 表の規模は 00:30 の 81 市場・19 チェーンから 77 市場・17 チェーンに減った（24 時間の窓から外れた市場があるため。理由は確かめていない）。
- 私（Opus）は受領書を読み直していない：このセッションから公開 RPC（arb1.arbitrum.io）は接続拒否（403）。数字はサーバー測定の写し。Dune はこのアカウントでは読み取り専用でクエリを実行できない。

## 結論
- 仮説 1：当たり（2 件）。ただし額は小さく、形は既知。
- Arbitrum：12 ドル級の借入の部分清算でも同じブロックで出せば 0.5 ドル残る。liq_flash_l2 の Arbitrum が小口の借り手を足切りしていないかを記録で確かめる価値がある（作り手・Opus 改善ループへの申し送り）。
- Manta：資金チェーン外・1 日 2 回。作らない。

## 次に作る 5 つ（00:30 から順番の変更なし）
| # | 何を | チェーン | 資金チェーンか | quantdesk にあるか |
|---|---|---|---|---|
| 1 | Base の Compound v2 型の遅い清算。まねる相手 0xb8bca973…（自己資金）と 0xceb3fe7e…（フラッシュ、+10.93 ドル・>=60s） | Base | はい | フラッシュの形は fb_liq_moonwell_base（ai_reviewed）。自己資金の形は無い |
| 2 | Liquity v2 本家の Trove 清算の paper、まねる相手 0x000000000004fbf65b56ae13b507556c2c06bff5 | Ethereum | いいえ（max_gas_gwei 0、オーナー判断） | 無い |
| 3 | HyperLend の paper、まねる相手 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b | HyperEVM | いいえ | 無い |
| 4 | Base Morpho の自己資金・直接呼び出しの清算（notes/earners/2026-12-17-base-morpho-ownfunds.md） | Base | はい | 近いものあり（fb_morpho_hold_base・fast_morpho_base） |
| 5 | Felix の Trove 清算（稼ぎ手は未特定） | HyperEVM | いいえ | 無い |

候補（稼ぎ手の確認待ち、変わらず）：Revert Lend の清算（Arbitrum）、Revert Compoundor v1 の起動（Polygon・Arbitrum・Base）。

## 出典
- wiki status/markets.json・status/runner.scoreboard.json（2026-12-17 16:15 UTC のコミット）
- https://arbiscan.io/tx/0x9198ed2cd1e18860d5a32d20a260f94f18dae2a9e672024fa6e142da1807585e （読んでいない）
