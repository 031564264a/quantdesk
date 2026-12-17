# 12-17 22:35 あいかわさんと同じ方法での稼ぎ手調査（定期実行）

**結論：新しい発見なし。** 表（wiki status/markets.json、12-17 13:15 UTC のコミット、86 市場・19 チェーン）に notes に無い清算契約は 0 件。表の外では Revert Lend（Uniswap v3 の LP を担保にした貸し借り、Arbitrum）が「誰でも清算できる」ことを文書で確かめたが、稼いでいる主体と受領書はまだ見つけていないので作らない。上位 5 の順番は 21:30 の回から変えない。

## 仮説
1. 21:30 の後の表の更新に、notes にまだ無い清算契約がいる。
2. 表の外の、まだ調べていないプロトコル（Revert Lend・Extra Finance xLend・Abracadabra・Ostium）に、資金チェーン（Base・Arbitrum・Polygon）で誰でも取れる清算がある。

## 測定
- **サーバー測定（wiki status/markets.json）**：net_usd 0.03 ドル超の証拠で、清算契約・送信者の先頭 10 文字が notes に無いものは送信者だけ 14 件。うち額の大きいものは morpho_base の送信者 0xe34fa7c2c84c31e847bc4256c73c4105305150c1（+2,519.81 ドル、同じブロック、tx 0x737702df…86af）だが、呼び出し先は既知の 0x583dcfef…（notes/earners/base-0x583dcfef.md、OEV の束ね役と見られる、速さ勝負で不可）。残りは ink 3 件、bsc 3 件（既知の契約を呼ぶ）、mantle 2、avalanche 2、soneium・bob・manta 各 1（0.05〜4.05 ドル）。**新しい清算契約は 0 件。**
- **サーバー測定（runner.scoreboard.json の u_earner_verify）**：plausible_evented は 9 件のまま。すべて既存のノート・単位に対応済み（base-0xb28ffbd2＝fb_liq_moonwell_base、mantle 4 件＝cx_mantle_pool_dust、arbitrum-0xb1c7571c・gnosis-0x10497611 は前回までに記録）。
- 私（Opus）は受領書を読み直していない（このセッションから中継・公開 RPC へは届かない。前回と同じ）。
- **読んだ（公開ページ、12-17）**
  - Revert Lend の文書「Liquidations」：「Liquidation is open and permissionless by design」「Any account can liquidate an unhealthy loan」。罰金は「2% to 10% of the debt value」で、債務が担保をどれだけ超えたかで上がる。清算者は債務を返して「collateral worth the debt plus a liquidation penalty」を受け取る。参考の bot を github.com/revert-finance/liquidator-js で公開し、運営自身も「backstop」として動かしている。**関数の形・チェーン・アドレス・フラッシュローンの有無は書かれていない。**
  - Dune のテーブル `revert_finance_arbitrum.v3vault_evt_liquidate` がある（列：liquidator・value・cost・reserve・missing・amount0・amount1）。value − cost で 1 件ごとのボーナスが出せる形。**アカウントは読み取り専用で実行できず、数字は取れていない。** 公開クエリの名前検索（「revert lend」）は 0 件。
  - Revert の紹介記事（mirror.xyz → paragraph.com へ転送）は許可待ちで読めなかった（回り込まない）。DefiLlama の revert-lend のページも同じく読めず。liquidator-js のリポジトリは対象外のリポジトリなので読んでいない。
  - DefiLlama extra-finance-xlend（保存版、12-06 時点）：TVL 71.5 万ドル（Base 63.3 万・OP 8.2 万）、貸出 30.0 万ドル、30 日で −41.3%。
  - 検索結果の見出しだけ：Abracadabra は MIM の閉鎖の提案（保有者は約 4 セントを回収）の記事。Ostium は「1,800 万ドルの流出（オラクル操作）で取引停止」の記事。どちらも本文は読んでいない。

## 結論
- 仮説 1：外れ。新しい清算契約なし。
- 仮説 2：
  - Revert Lend（Arbitrum）：**誰でも清算できることは確か。稼ぎ手は未特定。** 運営が参考 bot を公開し自分でも動かしているので、運営の bot と同じ速さの競争になりやすい。次はサーバーの research レーンで V3Vault の Liquidate イベント（Dune の列と同じ）を読み、liquidator（＝tx.from か契約か）・value − cost・同じブロックか後かを数える。稼ぎ手が受領書でプラスなら、上位 5 に入れる。
  - Extra Finance xLend：TVL 71.5 万・貸出 30 万ドルで小さすぎる。**作らない。** 再開条件：貸出 500 万ドル超。
  - Abracadabra・Ostium：閉鎖の提案・流出事件の見出しのみ。**作らない（調べ直さない）。**

## 次に作る 5 つ（21:30 から順番の変更なし）
| # | 何を | チェーン | 資金チェーンか | quantdesk にあるか |
|---|---|---|---|---|
| 1 | Base の Compound v2 フォークの遅い自己資金清算、まねる相手 0xb8bca97339555fae3fdc2f71fe9101ca70111b6c | Base | はい | 無い |
| 2 | Liquity v2 本家の Trove 清算の paper、まねる相手 0x000000000004fbf65b56ae13b507556c2c06bff5 | Ethereum | いいえ（max_gas_gwei 0、オーナー判断） | 無い |
| 3 | HyperLend の paper、まねる相手 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b | HyperEVM | いいえ | 無い |
| 4 | Base Morpho の自己資金・直接呼び出しの清算（notes/earners/2026-12-17-base-morpho-ownfunds.md） | Base | はい | 近いものあり（fb_morpho_hold_base・fast_morpho_base） |
| 5 | Felix の Trove 清算（稼ぎ手は未特定） | HyperEVM | いいえ | 無い |

候補（稼ぎ手の確認待ち）：Revert Lend の清算（Arbitrum、資金チェーン、quantdesk に無い）。

## 出典
- https://docs.revert.finance/revert/revert-lend/liquidations
- https://defillama.com/protocol/extra-finance-xlend
- https://mirror.xyz/revertfinance.eth/ER1MIjVVwZPK9Bbp0Ir1gVDkn3PXxH4pA77Q4H964Xg（読めず）
- https://www.theblock.co/post/348059/hacker-steals-13-million-in-abracadabras-magic-internet-money-seemingly-using-a-flash-loan-attack（見出しのみ）
- https://cryptobriefing.com/ostium-18m-exploit-oracle-manipulation/（見出しのみ）
