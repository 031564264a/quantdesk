# fb_liq_venus_bsc（Fable、12-17 20:30 JST、新しい paper の単位＋本番用の契約）

定期の bot 作り。実資金なし・送信なし・鍵なし。live/ai_reviewed.json には載せていない（機械の関門が paper のプラスを確かめてから）。
bsc は本番の損失上限の表の max_gas_gwei に無いので、オーナーが足すまでデプロイも送信も起きない。

## なぜ資金のある 3 チェーンではないか・なぜ 1 つだけか
- 市場の表（wiki status/markets.json、12-17 20:15 JST、86 市場）で、プラスの合計が 0.03 ドルを超える Base・Arbitrum・Polygon の市場は、どれも既に単位か本番がある
  （市場のアドレスで bots/・live/ を検索して確かめた）。調査ノート（12-17 19:25）の上位 5 は 1〜4 位が作成済み、5 位（Felix）は稼ぎ手が未特定。
- まだ誰も試算していない市場でいちばん大きいのが、前回（19:30 のノート）に「次の候補」とした bsc の comp2_bsc_0xfd5840 ほか（同じ相手 0x21b7d28b…、5 件・約 223 ドル/24h）。
- 見送り：comp2_avalanche_0xbeb5d4（1 件・+96.57 ドル・自己資金・同じブロック）。証拠が 1 件で、avalanche に手数料なしの貸し手（Morpho）が見当たらない。証拠が 3 件を超えたら作る。

## 仮説
bsc の Venus の清算は、24 時間で 5 件・約 223 ドルを 1 つの契約（0x21b7d28b…、送信者は毎回違う）が取っている。証拠はどれも同じブロック。
同じ形（フラッシュローン → Venus の Liquidator 契約ごしの清算 → 集中流動性のプールで換金）を 60 秒おきに試算すれば、
「相手より先にガス後プラスを見ていた回（won_race）が何割あるか」を数字で出せる。0 割なら速さ勝負で負けと分かり、止める。

## まねた相手（数字はサーバーの u_liq_missed、wiki status/markets.json。私はこの作業場からチェーンを読めていない）
- 契約 0x21b7d28b882772a1cfe633daee6f42ebb95dec4e（関数 0x4317ca01）。LiquidateBorrow の liquidator はどれも Venus の Liquidator 契約
  0x0870793286aada55d39ce7f82fb2766e8004cf43（notes/earners/bsc-0x08707932.md。「清算者が 1 人」に見えるのはこの契約ごしだから）。
- 0x75c6bc40…7fe3（ブロック 139697362）：Aave v3 のフラッシュ → 借入 0x55d39832…7955 を約 1271.16 返済 → 担保の市場 0xf508fcd8…92c8 → プール 0x9f599f3d…da61。+132.07 ドル。
- 0xf62f32a0…7c4e：+51.59 ドル。0x651ae184…a3c4：+35.41 ドル。0x04869ae6…c938：+3.21 ドル。0x7c61c662…8baa：+0.64 ドル。
- 同じ関数 0x4317ca01 の契約は base・arbitrum・ink にもある（notes/2026-12-17-1405-aikawa-research.md）。u_earner_verify の plausible_evented には入っていない。

## 測定方法
fb_liq_moonwell_base（Compound v2 型）を写し、Venus の形に変えた（コードは写しで、単位どうしは import しない）。
- **清算の入口が違う。** Venus は vToken.liquidateBorrow を直接呼ぶと Comptroller が断り、Liquidator 契約の liquidateBorrow(vDebt, borrower, repay, vColl) ごしにだけ通る
  （相手の証拠の liquidator の欄から。関数の形は私の知識で、オンチェーンでは未確認）。契約は Opus が確かめた CForkLiquidator から 4 点だけ変えた：
  入口を Liquidator 契約に／そのアドレスを slot 4 に／担保がネイティブの市場（underlying() が無い）なら資産を WBNB とみなす／pancakeV3SwapCallback を足す。
  テストが元の契約と行ごとに読み比べ、消えた 9 行・足した 17 行がこの 4 点だけであることを確かめる。live/ai_live.py の静的検査は通る。
- **アドレスを記憶から書かない。** 12-14 の ds_scout_liq_venus_bsc は市場のアドレスを書き間違えていた（vETH・vBTC の後半が証拠と違う）。
  この単位は、証拠の市場 0xfd5840cd…0255 の comptroller() から Comptroller を引き、getAllMarkets()・oracle()・liquidatorContract() を読む。
  liquidatorContract() が相手の Liquidator 契約と違えば market_config_bad で止まる。貸し手・WBNB・換金のプールも証拠から。
- 取引所は相手のプール 9 つの factory()・token0()・token1()・fee() から引く（fb_liq_aavefork_bsc_cb06 と同じ）。
- 借入がネイティブ（BNB）の建玉は試算しない（契約が借りて返す形にしていない）。担保が BNB の建玉は試算する。
- 他人の清算は、取引の宛先を読んで相手の契約かどうかを数える（1 回 5 件まで）。
- 中継への負荷：1 回に Multicall 最大 40 回（借り手 2,400 人 ÷ 60）＋ eth_getLogs（市場 10 個ずつ）。重ければ MAX_BORROWERS を下げる。

## 弱いところ（正直に）
- 証拠 5 件はどれも同じブロック。60 秒おきでは lost_race が大半になるはず。この単位の役目は「何割負けるか」を測ること。
- Liquidator 契約の関数の形・取り分が vToken で届くこと・国庫の取り分（清算ボーナス 10% のうち約半分）は未確認。違えば sim_revert_protocol が並ぶ。
- VAI の借入がある借り手は、Liquidator 契約が先に VAI の清算を求めて断る可能性がある（その借り手は試算が通らない）。
- Comptroller が新しい版で closeFactorMantissa()・liquidationIncentiveMantissa() を持たない場合は既定（0.5・1.1）で進む（params.src に default と出る）。
- 貸し手：Morpho（bsc）に借入の資産が無ければ Aave v3（手数料 0.05%）に回る。相手の大半はプール自身から借りている（その形は作っていない）。

## 前後で比べる指標
- 前の値：Venus を試算する単位は 0（positive_verified 0）。市場の表の相手のプラスの合計 約 223 ドル/24h（5 件）。
- 後で測る：positive_verified、fail_by_kind の内訳、race_cum の won_race ÷（won_race＋lost_race）、earner_seen、liquidator_check、params.src、sec（1 回の所要秒）。

## テスト
tests/test_fb_liq_venus_bsc.py：22 本が通る（ネットワークなし 17 本＋ anvil で埋め込みバイトコードを動かす 5 本。anvil の 5 本もこの作業場で動かした）。
anvil のまね（contracts/test/Mocks.sol）は「Liquidator 契約ごしでない清算を番号 1 で断る vToken」「国庫の分を引いて vToken を渡す Liquidator 契約」
「underlying() が無く 2,300 ガスでネイティブを送る市場」。利益は返済額の 5%（10% − 国庫 5%）と 1 wei まで一致。全体は 387 passed・13 skipped。
道具は前回のノートのとおり npm から（solc@0.8.24・@foundry-rs/anvil）。前：この単位なし → 後：22 本。

## 結論
まだ無い（サーバーで動いてから）。3 日で race_cum が lost_race だけ・sim_positive_step 0 なら止める。
market_config_bad・sim_revert_protocol ばかりなら設定か Liquidator 契約の想定違いなので Opus が見る。
