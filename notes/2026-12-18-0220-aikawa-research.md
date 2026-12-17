# 12-18 02:20 あいかわさんと同じ方法での稼ぎ手調査（定期実行）

**結論：新しい発見なし。** 上位 5 の順番は 01:20・00:30 の回から変えない。

## 仮説
1. 01:20 の回の後の表の更新（wiki status/markets.json、12-17 17:15 UTC＝12-18 02:15 JST のコミット）に、notes・bots・agents にまだ無い清算者（清算契約）がいる。

## 測定（サーバー測定の写し。私は受領書を読み直していない）
- markets.json：64 市場・17 チェーン（01:20 の 77 市場から減少。24 時間の窓から外れたため。理由は確かめていない）。
- net_usd 0.03 ドル超の証拠で、liquidator 欄が notes・bots・agents に無いもの：**0 件**。
- 送信者だけ新しいもの 8 件（morpho_ethereum 0x1e74f65f +7.72・0xa97994a6 +5.19、aave_polygon 0x8114fe8f +1.50、mantle 0x73f7a952 +2.73・0x87376d4a +0.11、soneium 0x73f7a952 +0.05、bob 0xe4b57b3e +0.05、manta comp2 0x66eaad87 +0.07）。どれも 01:20 の回で数えた「送信者だけ新しい」と同じ群で、清算契約は既知。別ノートにしない。
- runner.scoreboard.json の u_earner_verify plausible_evented 9 件はすべて既存のノート（notes/earners/）。
- 受領書の読み直しはしていない（このセッションから公開 RPC は前回と同じく届かない想定、Dune はこのアカウントでは読み取り専用でクエリを実行できない）。

## 結論
- 仮説 1：外れ。1 時間では新しい清算契約は現れない。表の更新が 15 分ごとでも、清算者の顔ぶれはほぼ変わらない。
- 次の回は表の差分だけでなく、表に無い市場（Revert Lend・Compoundor など候補欄）の稼ぎ手を公開資料から探す方が当たりやすい。

## 次に作る 5 つ（変更なし、詳細は notes/2026-12-18-0120-aikawa-research.md）
1. Base の Compound v2 型の遅い清算（0xb8bca973・0xceb3fe7e）— Base・資金あり・フラッシュ形は fb_liq_moonwell_base
2. Liquity v2 本家の Trove 清算 paper（0x000000000004fbf6…）— Ethereum・オーナー判断
3. HyperLend の paper（0xe2d4f0d5…）— HyperEVM・資金なし
4. Base Morpho の自己資金・直接呼び出し清算 — Base・資金あり・近いもの fb_morpho_hold_base
5. Felix の Trove 清算（稼ぎ手未特定）— HyperEVM・資金なし

## 出典
- wiki status/markets.json・status/runner.scoreboard.json（2026-12-17 17:15 UTC のコミット）
