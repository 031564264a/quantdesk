# 12-18 00:30 あいかわさんと同じ方法での稼ぎ手調査（定期実行）

**結論：新しい清算契約 2 件（Base 1・Ethereum 1）。** 資金チェーンで意味があるのは Base の 0xceb3fe7e（Compound v2 型の市場 0xedc817 を、Morpho フラッシュ＋v3 換金で 60 秒以上遅れて取り +10.93 ドル）。quantdesk の fb_liq_moonwell_base と同じ形で、「遅くても 10 ドル級が残る」証拠になる。上位 5 の順番は変えず、1 位の補強として書く。

## 仮説
1. 23:20 の回の後の表の更新（wiki status/markets.json、12-17 15:15 UTC＝12-18 00:15 JST のコミット、81 市場・19 チェーン）に、notes・bots にまだ無い清算契約がいる。

## 測定
- **サーバー測定（wiki status/markets.json）**：net_usd 0.03 ドル超の証拠で、清算契約の先頭 10 文字が notes・bots に無いもの **2 件**。
  - base 0xceb3fe7e…（comp2_base_0xedc817、+10.93 ドル、>=60s、Morpho フラッシュ、cbBTC→USDC を v3 プール 0xfbb6eed8… で換金）→ notes/earners/2026-12-18-base-0xceb3fe7e.md
  - ethereum 0xe7f38ecd…（aave_ethereum、+218.65 ドル、same_block、自己資金 USDT 約 5600、v3・v4・Balancer の多段換金）→ notes/earners/2026-12-18-ethereum-0xe7f38ecd.md
  - 市場 comp2_base_0xedc817：24 時間 151 回、清算者 15、遅い割合 0.87、遅くても取れた純益 12.48 ドル（その大半がこの 1 件）。
- 送信者だけ新しいもの 15 件（aave_ethereum 2、aave_arbitrum 0x8640d1bc の 2 件 +580.98・+125.91（清算契約 0x8ad1ae9d は既知）、aave_base 0xacb1aa42 +25.86（契約 0x583dcfef 既知）、ink 2、mantle 2、bsc 3、soneium・bob・manta 各 1）。清算契約は既知なので別ノートにしない。
- 私（Opus）は受領書を読み直していない：中継・公開 RPC（mainnet.base.org）は接続拒否、basescan・etherscan の取引ページは取得の許可待ちで読めなかった。数字はサーバー測定の写し。

## 結論
- 仮説 1：当たり（2 件）。
- Base 0xceb3fe7e：fb_liq_moonwell_base（ai_reviewed 済み）と同じ「Morpho フラッシュ＋清算＋v3 換金」。この市場は遅い割合 0.87 で、速さ勝負でなくても取れる。次に確かめるのは、fb_liq_moonwell_base の paper の候補に cbBTC 担保／USDC 借入・プール 0xfbb6eed8… のルートが入っているか（サーバーの paper 記録で）。
- Ethereum 0xe7f38ecd：速さ勝負・自己資金・資金チェーン外。作らない。aave_ethereum の遅い者の取り分がほぼ無い（遅くても取れた純益 0.01 ドル）ことの裏付け。

## 次に作る 5 つ（順番は 21:30 から変えない。1 位に今回の証拠を足す）
| # | 何を | チェーン | 資金チェーンか | quantdesk にあるか |
|---|---|---|---|---|
| 1 | Base の Compound v2 型の遅い清算。まねる相手 0xb8bca973…（自己資金）と **0xceb3fe7e…（フラッシュ、今回 +10.93 ドル・>=60s）** | Base | はい | フラッシュの形は fb_liq_moonwell_base（ai_reviewed）。自己資金の形は無い |
| 2 | Liquity v2 本家の Trove 清算の paper、まねる相手 0x000000000004fbf65b56ae13b507556c2c06bff5 | Ethereum | いいえ（max_gas_gwei 0、オーナー判断） | 無い |
| 3 | HyperLend の paper、まねる相手 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b | HyperEVM | いいえ | 無い |
| 4 | Base Morpho の自己資金・直接呼び出しの清算（notes/earners/2026-12-17-base-morpho-ownfunds.md） | Base | はい | 近いものあり（fb_morpho_hold_base・fast_morpho_base） |
| 5 | Felix の Trove 清算（稼ぎ手は未特定） | HyperEVM | いいえ | 無い |

候補（稼ぎ手の確認待ち、23:20 から変わらず）：Revert Lend の清算（Arbitrum）、Revert Compoundor v1 の起動（Polygon・Arbitrum・Base）。

## 出典
- wiki status/markets.json（2026-12-17 15:15 UTC のコミット）、status/runner.scoreboard.json
- https://basescan.org/tx/0xfd6e96b75b0e5d658a5ec711cb20a895d5003ee1e6de5b7a4d3e38c57ec0bcf4 （取得の許可待ちで読めず）
- https://etherscan.io/tx/0xb1c52a5e29fd98054cd859e19534596bd4359b774e5e097196f9f8affd79da00 （同上）
