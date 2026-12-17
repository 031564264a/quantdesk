# fb_liq_aavefork_avax_b702（Fable、12-17 22:30 JST、新しい paper の単位＋本番用の契約の写し）

定期の bot 作り。実資金なし・送信なし・鍵なし。live/ai_reviewed.json には載せていない（機械の関門が paper のプラスを確かめてから）。
avalanche は本番の損失上限の表の max_gas_gwei に無いので、オーナーが足すまでデプロイも送信も起きない。

## なぜ資金のある 3 チェーンではないか
- 市場の表（wiki status/markets.json、12-17 22:15 JST の版、86 市場）で、プラスが 0.03 ドルを超える市場のうち Base・Arbitrum・Polygon のものは、
  どれも既に単位か本番がある（アドレスで bots/・live/bots/ を引いて確かめた。aave_polygon は本番 liq_flash_l2 の CHAINS に入っている）。
- 調査ノート（12-17 21:30）の上位 5 は 1〜4 位が作成済み、5 位（Felix）は稼ぎ手が未特定。
- 表でまだ誰も試算していない市場は avalanche に 3 つ（comp2_avalanche_0xbeb5d4 +96.57 ドル、aave2_avalanche +0.47、aave_auto_avalanche_0xb702ce +0.36）と
  ethereum の Compound v2 型 3 つ・bsc の小口。今回は、既にある契約（AaveForkLiquidator）がそのまま当てはまる avalanche の Aave 型 2 つを作った。
- 見送り：comp2_avalanche_0xbeb5d4（1 件・+96.57 ドル、清算人 0x501fc87d…、自己資金・3 段の換金）。CForkLiquidator の貸し手は Morpho と Aave v3 で、
  Aave v3（Avalanche）から借りる形で作れる見込みだが、AVAX の市場（underlying() が無い型）の扱いと Comptroller の確かめが要る。証拠が 1 件なので次回。

## 仮説
Avalanche の Aave 型フォーク（プール 0xb702ce183b4e1faa574834715e5d4a6378d0eed3）は 24 時間で清算 1 件・清算者 1 人。相手は Balancer のフラッシュで
担保＝借入（WAVAX）の清算をして、換金なしで返済の 1 割を残している。同じ形を 60 秒おきに試算すれば、清算者が 1 人しかいない市場で先に見える回があるかを数字で出せる。

## まねた相手（数字はサーバーの u_liq_missed、wiki status/markets.json の aave_auto_avalanche_0xb702ce。私はこの作業場からチェーンを読めていない）
- 契約 0xfa0072d7776c7d960df2f33d8eb1628aca6a2525（送信者 0xf68da72c…b044、関数 0x00000000）：Balancer の Vault 0xba122222…f2c8 のフラッシュ →
  liquidationCall（担保・借入とも WAVAX、返済 0.650016645445334863 枚、借り手 0xbf5d24cd…0281）→ 換金なし。残り 0.065001664544533486 WAVAX。+0.3591 ドル・同じブロック。
  証拠 0xf24d984b1836c381ce22b68ae63dc8f41def251467b0121d816f1c424d6d84c1（ブロック 103319012）。notes/earners/avalanche-0xfa0072d7.md。
- u_earner_verify の plausible_evented には入っていない（根拠は市場の表と scout のノート）。

## 測定方法
fb_liq_aavefork_bsc_cb06 と同じ流れ（コードは写しで、単位どうしは import しない）。違うところ：
- 契約は fb_liq_aavefork_arb の live/Contract.sol と 1 文字も違わない写し（Opus が 12-17 14:55 に確かめた中身）。埋め込みのバイトコードも既にある写しと同じ。
- 貸し手は相手と同じ Balancer（src 1）→ プール自身（src 2）。Morpho は置かない（Avalanche にあるか確かめられない）。
- 取引所のアドレスは書かない。Avalanche の清算者たちの証拠のプール（集中流動性 5・v2 型のペア 2）の factory()・token0()・token1()・fee() を起動時に読む。
  **v2 型のペアも相手のプールから引けるようにした**（前は集中流動性だけ）。担保と借入が同じ資産のときはプールを読まない。
- オラクルに BASE_CURRENCY_UNIT() が無いとき、ステーブルの価格が 8 桁の 1 ドル前後なら目盛りを 8 桁のドル建てと見る（unit_src に oracle / guess_usd8 / default で出る）。

## 弱いところ（正直に）
- 証拠は 24 時間の 1 件・0.36 ドルだけ。毎日あるかは分からない。相手は同じブロックで取っている。60 秒おきでは lost_race になりやすい。
- 未確認（サーバーの最初の回で出る）：プールが Aave 型の読み口を持つか・v2 型か v3 型か、オラクルの目盛り、WAVAX の価格があるか、
  Balancer に借入の資産の残高があるか、中継の avalanche が state override 付きの eth_call を通すか。プロトコルの名前。
- USDC.e（0xa7d7079b…）・DAI.e（0xd586e7f8…）という名前は私の推定で、オンチェーンでは確かめていない（コードでは証拠のアドレスとしてだけ使う）。

## 前後で比べる指標
- 前の値：このプールを試算する単位は 0（positive_verified 0）。市場の表のプラスの合計 0.36 ドル/24h。
- 後で測る：positive_verified、fail_by_kind の内訳、race_cum の won_race ÷（won_race＋lost_race）、venue_factories、unit_src、earner_seen。

## テスト
tests/test_fb_liq_aavefork_avax_b702.py：24 本（ネットワークなし 20 本＋ anvil で埋め込みバイトコードを動かす 4 本）。この作業場で anvil の分も動かした
（道具は 19:30 のノートのとおり npm の solc 0.8.24 と anvil）。全体：道具なし 372 passed・49 skipped → 412 passed・58 skipped、道具あり 457 passed・13 skipped。

## 結論
まだ無い（サーバーで動いてから）。3 日で race_cum が lost_race だけ・sim_positive_step 0 なら止める。market_config_bad が続くなら設定の問題なので Opus が見る。
