# 12-17 23:20 あいかわさんと同じ方法での稼ぎ手調査（定期実行）

**結論：新しい発見なし。** 表（wiki status/markets.json、12-17 14:15 UTC＝23:15 JST のコミット、85 市場・19 チェーン）に notes に無い清算契約は 0 件。表の外では Revert Compoundor（Uniswap v3 の LP の自動複利、harvest 型）を初めて調べたが、v1 は運営が「廃止」と書いており、稼いでいる起動者と受領書を見つけていないので作らない。上位 5 の順番は 21:30 の回から変えない。

## 仮説
1. 22:35 の回の後の表の更新に、notes にまだ無い清算契約がいる。
2. Revert Compoundor の autoCompound は誰でも起動でき、起動者が報酬（reward0/reward1）を受け取る。Base・Arbitrum・Polygon に契約があり、資金チェーンで作れる。

## 測定
- **サーバー測定（wiki status/markets.json）**：net_usd 0.03 ドル超の証拠で、清算契約の先頭 10 文字が notes・bots に無いもの **0 件**。送信者だけ新しいもの 11 件（ink 3 件 0.50〜4.05 ドル、bsc の 0x08707932… を呼ぶ 3 件 0.12〜3.21、mantle 2、soneium・bob・manta 各 1、0.05〜0.11 ドル）。22:35 の回と同じ顔ぶれ（avalanche 2 件は表から消えた）。どれも資金チェーンの外で、清算契約は既知。
- 私（Opus）は受領書を読み直していない（このセッションから中継・公開 RPC へは届かない。前回と同じ）。
- **読んだ（公開ページ、12-17）**
  - Revert の v1 Auto-compounder FAQ（保存版）：「This applies to the now deprecated v1 auto-compounder」「Anyone can trigger the auto-compounding function.」。報酬は「Two percent of the compounded fees」（運営が下げることだけできる）で、その内訳が totalRewardX64（運営分を含む全体、2% から）と compounderRewardX64（起動者分、全体より小さい）。**起動者の取り分の % は書かれていない。** 起動の目安は「unclaimed fees are more than 100x the gas cost」。運営は「Revert is maintaining its own auto-compounding bot」。
  - v1 の契約アドレス（FAQ の探索サイトへのリンク）：Ethereum・Arbitrum・Polygon・Optimism 0x5411894842e610C4D0F6Ed4C232DA689400f94A1、BNB 0x98eC492942090364AC0736Ef1A741AE6C92ec790、Base 0x4a8c2bdf0d8d2473b985f869815d9caa36a57ee4。
  - 技術文書の概要ページは「designated operator account」が autoCompound を呼ぶ、と FAQ と食い違う書き方。Arbitrum の 0x4f8629c1056d7c7fc7e132ad2234761488baa9be（AutoRange、Revert の新しい自動化）は `operators[msg.sender]` でなければ `Unauthorized()`＝**誰でもは起動できない**（arbiscan の保存版のソース）。報酬は MAX_REWARD_X64＝2% で運営が受け取る形。
  - Dune：デコード済みテーブル `revert_finance_multichain.revertcompoundor_call_autocompound`（arbitrum・ethereum・optimism・polygon）と `compoundor_call_autocompound`・`compoundor_evt_autocompounded`（base・bnb）があり、call_tx_from と output_reward0/1 で起動者ごとの報酬が数えられる形。**アカウントは読み取り専用で実行できず、数字は取れていない。** 公開クエリ（kalinbas の 1074611・1074739、Aperture の 3953808、2389427、Rosco の 1112420）はどれも保存結果が無かった。
  - Revert の how-to-auto-compound のページは 404。

## 結論
- 仮説 1：外れ。新しい清算契約なし。
- 仮説 2：**未確定。** v1 Compoundor は「誰でも起動」と書かれているが、廃止扱いで新規の位置が入らず、運営自身の bot が手数料が 100 倍のガスを超えた所で起動する。起動者の取り分（2% のうちいくら）も不明。新しい AutoRange は operator 限定で取れない。**稼いでいる起動者と受領書が無いので作らない**（手法の原則：根拠が無いものは作らない）。
  - 次に見るなら：サーバーの research レーンで Polygon・Arbitrum・Base の v1 契約の AutoCompounded イベント（直近 30 日）を数え、tx.from が運営以外にいるか、1 件の reward（起動者分）− ガスがプラスかを確かめる。呼び出し関数 compounderRewardX64() の値も読む。運営以外にプラスの起動者がいれば earners ノートを作り、上位 5 に入れる。
- Revert Lend の清算（22:35 の候補）は今回も稼ぎ手が未特定のまま。

## 次に作る 5 つ（21:30 から順番の変更なし）
| # | 何を | チェーン | 資金チェーンか | quantdesk にあるか |
|---|---|---|---|---|
| 1 | Base の Compound v2 フォークの遅い自己資金清算、まねる相手 0xb8bca97339555fae3fdc2f71fe9101ca70111b6c | Base | はい | 無い |
| 2 | Liquity v2 本家の Trove 清算の paper、まねる相手 0x000000000004fbf65b56ae13b507556c2c06bff5 | Ethereum | いいえ（max_gas_gwei 0、オーナー判断） | 無い |
| 3 | HyperLend の paper、まねる相手 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b | HyperEVM | いいえ | 無い |
| 4 | Base Morpho の自己資金・直接呼び出しの清算（notes/earners/2026-12-17-base-morpho-ownfunds.md） | Base | はい | 近いものあり（fb_morpho_hold_base・fast_morpho_base） |
| 5 | Felix の Trove 清算（稼ぎ手は未特定） | HyperEVM | いいえ | 無い |

候補（稼ぎ手の確認待ち）：Revert Lend の清算（Arbitrum）、Revert Compoundor v1 の起動（Polygon・Arbitrum・Base）。どちらも資金チェーンで、quantdesk に無い。

## 出典
- https://docs.revert.finance/revert/resources/auto-compounder-faq
- https://docs.revert.finance/revert/resources/auto-compounder-v1-faq
- https://docs.revert.finance/revert/technical-docs/auto-compounder
- https://docs.revert.finance/revert/technical-docs/auto-compounder/how-to-auto-compound（404）
- https://arbiscan.io/address/0x4f8629c1056d7c7fc7e132ad2234761488baa9be（保存版）
- https://dune.com/queries/1074739 、https://dune.com/queries/3953808 （保存結果なし）
