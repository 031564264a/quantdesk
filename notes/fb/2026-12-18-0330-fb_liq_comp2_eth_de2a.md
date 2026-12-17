# fb_liq_comp2_eth_de2a（Fable、12-18 03:30 JST、新しい paper の単位＋本番用の契約の写し）

定期の bot 作り。実資金なし・送信なし・鍵なし。live/ai_reviewed.json には載せていない（機械の関門が paper のプラスを確かめてから）。
Ethereum は本番の損失上限の表の max_gas_gwei が 0 なので、オーナーが変えるまでデプロイも送信も起きない。

## なぜ資金のある 3 チェーンではないか・なぜ 1 つだけか
- 市場の表（wiki status/markets.json、12-18 03:15 JST の版、60 市場）を市場のアドレスで bots/・live/bots/ と突き合わせた。
  Base・Arbitrum・Polygon で証拠の取引がある市場は、どれも既に fb_ の単位か本番がある。残り（comp2_arbitrum_0xf8ec0f、euler_base、euler_polygon の 2 つ）は
  02:30 の回と同じ顔ぶれで、証拠の取引が 0 件。まねる相手が書けないので作らない。
- 調査ノート（12-18 02:20）の上位 5 は変更なし。1〜4 は既に単位がある。5（Felix）は稼ぎ手が未特定。
- u_earner_verify の plausible_evented は 02:30 の回で使い切った（残りは既に単位あり）。
- 3 チェーンの外で、証拠の取引があり・単位が無く・「遅くても取れた分」が残っている市場は 2 つ：aave_auto_manta_0x2f9bb7（+0.55 ドル）と
  comp2_ethereum_0xde2af8（+0.27 ドル）。前者は 01:30・02:30 の回と同じ理由で見送り（集中流動性のプール 2 つの flash() という、今ある契約に無い借り方。
  カードは ready だが cardfill は HTTP 401 で止まっている）。後者は**今ある契約（CForkLiquidator）のままで相手と同じ形が作れる**ので、これを作った。
- 見送り：comp2_ethereum_0x6f95d4（+13.37 ドル・清算者 1 人。相手は自己資金で、同じブロックに取り、同じ取引でほかの売買もしている＝速さ勝負。
  60 秒おきの paper では lost_race しか出ない見込み）、comp2_manta_0x033f5e（+0.07 ドル 1 件・同じブロック・集中流動性のプールの flash）、
  aave_auto_soneium_0x3c3987（02:30 の回と同じ）。

## 仮説
Ethereum の Compound v2 型の市場（cToken 0xde2af899…b4a4）では、同じ資産を預けて借りている小さな借り手が清算できる状態になっても 300 秒より後まで残り、
契約 0x8b81de2d… が元手なし（Morpho のフラッシュローン）で拾っている。借入と担保が同じ資産なので売る必要がなく、換金の滑りも無い。
同じ形を 60 秒おきに試算すれば、Ethereum のガス後にプラスが残るか・相手より先に見える回があるかを数字で出せる。

## まねた相手（数字はサーバーの u_liq_missed。私はこの作業場からチェーンを読めていない＝受領書は未確認）
- 契約 0x8b81de2db756a980fbdc36ea1658c33cb73dd46b（関数 0x024181a6、送信者 0xfe836081738af7cc0b7c7e5edc5127a3f62602e1）。
- 0x930db483ee477bf94912e6eacb24c24a728d9cd6d05ea2b269232fd0d600d3f2（ブロック 26645488）：Morpho のフラッシュ → cToken 0xde2af899… の liquidateBorrow
  （借り手 0x3f7c10cb…c7f6、資産 0x0bc529c0…d93e を 0.003433562463258648 返済、担保の市場も同じ cToken）→ 換金の記録なし。
  手元に残った分：同じ資産 0.000165186 と WETH 0.000172864。ガス後 +0.2652 ドル、>300 秒。
- 弱い根拠であること：証拠は 1 件・24 時間の清算も 1 件。plausible_evented には入っていない。notes/earners/ にこの相手のノートは無い。

## 測定方法
fb_liq_comp2_base_fd68（Compound v2 型）を写した（単位どうしは import しない）。変えたのは 6 点：
1. チェーンを Ethereum に。貸し手は Morpho（同じアドレス。表の lender）と Aave v3 の Pool（fb_liq_aave2_eth と同じ値）。
2. プール探しの工場を Uniswap v3・v2 の 2 つに（契約が受け付ける種類 0・3 だけ）。同じ資産ならルートは空で、工場は読まない。
3. **オラクルの目盛りを決め打ちしない。** USDC の市場の価格が 1 前後ならドル建て、そうでなければその逆数を掛ける（ETH 建てのフォーク向け）。出どころは unit_src。
4. **ETH の価格は WETH/USDC の集中流動性のプール（工場から引く）の slot0 から。** この Comptroller に WETH の市場が無くてもガス代をドルにできる。読めなければ市場のオラクル。
5. L1 に載せる分は無い（Ethereum）。塵の下限は 2 ドル、さかのぼりは約 90 日、ログ読みは 60 秒で打ち切り（市場が多い Comptroller 向け）。
6. 試算が全部リバートした借り手には、Morpho がその資産を返済額以上持っているかを morpho_has に出す（相手と同じ借り方ができるかの切り分け）。
- 契約（live/Contract.sol）と埋め込みのバイトコードは fb_liq_moonwell_base（12-17 に Opus が確かめた中身）と 1 字も違わない。テストが確かめる。
  ガス後プラスのとき、fb_liq_moonwell_base と同じ形で intents を出す（minProfit は試算の利益の半分）。

## 弱いところ（正直に）
- **オンチェーンは何も確かめていない**（この作業場から中継に届かない）。プロトコルの名前、Comptroller、オラクルの目盛り、redeem が通るかは未確認。
- 相手の手元に WETH も残っている。相手が借りたのが借入の資産そのものでなく、別の資産を借りて替えていたなら、この契約の形（借入の資産を借りる）は
  Morpho にその資産が無いと通らない。そのときは morpho_has が false・revert_no_data になり、Aave v3（src 1）にその資産があるかで決まる。
- ネイティブの市場（underlying() が無い cToken）は使わない。ETH を借りている・ETH を担保にしている借り手は試算できない。
- Ethereum のガス。清算 1 回 40 万ガス前後として、1 gwei・ETH 1,500 ドルで 0.6 ドル。相手の +0.27 ドルはガスが安い時間の数字のはずで、プラスは少ない見込み。
- 借り手探しは Borrow・LiquidateBorrow のログを約 90 日さかのぼるだけ。それより古い借り手は、相手が清算したとき（その回は lost_race）に初めて分かる。
- anvil で契約を動かすテストは写していない（この作業場に solc・anvil が無い。同じバイトコードを元の 2 つのテストが動かす）。

## 前後で比べる指標
- 前の値：この市場を試算する単位は 0（positive_verified 0）。相手は 24 時間で 1 件・+0.27 ドル。
- 後で測る：positive_verified、fail_by_kind の内訳（sim_revert_protocol / sim_negative / dust_skipped / race_lost / price_unreliable）、
  race_cum の won_race ÷（won_race＋lost_race）、earner_seen、evidence_underlying_match、unit_src・eth_src、candidates の same_asset・morpho_has・gas_usd。

## テスト
tests/test_fb_liq_comp2_eth_de2a.py：20 本（ネットワークなし 19 本が通る。solc が要る 1 本はこの作業場では飛ばされた）。
全体：488 passed・77 skipped → 507 passed・78 skipped（この作業場では足りない Python の部品を入れてから測った）。

## 結論
まだ無い（サーバーで動いてから）。3 日で sim_positive_step 0、または sim_revert_protocol（morpho_has false）・sim_negative ばかりなら止める。
market_config_bad なら証拠の市場の想定違いなので Opus が見る。
