# fb_liq_aavefork_manta_2f9b（Fable、12-18 04:30 JST、新しい paper の単位＋本番用の契約の写し）

定期の bot 作り。実資金なし・送信なし・鍵なし。live/ai_reviewed.json には載せていない（機械の関門が paper のプラスを確かめてから）。
manta は本番の損失上限の表の max_gas_gwei に無いので、オーナーが足すまでデプロイも送信も起きない。

## なぜ資金のある 3 チェーンではないか
- 市場の表（wiki status/markets.json、12-18 04:15 JST の版、59 市場）を市場のアドレスで bots/・live/bots/ と突き合わせた。
  Base・Arbitrum・Polygon で証拠の取引がある市場は、どれも既に fb_ の単位か本番（liq_flash_l2 は polygon・arbitrum・base を持つ）がある。
  残り（comp2_arbitrum_0xf8ec0f、euler_base、euler_polygon の 2 つ）は証拠の取引が 0 件。まねる相手が書けないので作らない（4 回続けて同じ）。
- 調査ノート（12-18 03:30）の上位 5 は変更なし（1〜4 は単位あり、5 は稼ぎ手未特定）。次点の Ajna は稼ぎ手の受領書が未確認なので作らない。
- u_earner_verify の plausible_evented 9 件は、どれも既に単位がある。
- 3 チェーンの外で、証拠の取引があり・単位が無く・「遅くても取れた分」が残っている市場は 2 つ：
  aave_auto_manta_0x2f9bb7（+0.55 ドル。この単位）と aave_auto_mantle_0xd9a413（+0.01 ドル。同じ回の fb_liq_aavefork_mantle_d9a4）。
- 見送り：comp2_ethereum_0x6f95d4（同じブロック・自己資金＝速さ勝負）、comp2_manta_0x033f5e（+0.07 ドル 1 件・同じブロック）、
  aave_auto_soneium_0x3c3987（同じブロック・+0.05 ドル）、aave_auto_mantle_0x5757b1（+0.0085 ドル・0 秒＋）。

## 前の 3 回が見送った理由と、この回の変え方
01:30・02:30・03:30 の回は「相手の借り方（集中流動性のプール 2 つの flash）が今ある契約に無い」として見送った。
この市場は表で唯一「清算者 1 人・全部 300 秒より後・プラスが残る」ので、**借り方だけを変えて**（清算するプール自身の flashLoanSimple＝今ある契約の src 2）試算する。
清算・換金・利益不足の取り消しは同じ。プールが v2 型で借りられないなら、それが数字（pool_layout: v2・sim_revert_protocol）で出る。

## 仮説
Manta の Aave 型のプール 0x2f9bb73a…b269 では、清算できる状態の借り手が 300 秒より後まで残り、清算者は 1 人（0x2a6b8052…）しかいない。
プール自身のフラッシュローン（手数料 0.05% 前後）で同じ清算を 60 秒おきに試算すれば、相手より先にガス後プラスが見える回がある。

## まねた相手（数字はサーバーの u_liq_missed。私はこの作業場からチェーンを読めていない＝受領書は未確認）
- 契約 0x2a6b805207eb0b81beff182de176483747e0d647（関数 0x680866c4、送信者 0xa59c4f8666d7bfa488ced5dabd498f4c55921ced）。
- 0x5392636fe937b561397b9863ad0704b6c188ea3f5f197b394b5c2ee19346fd19（ブロック 10329594）：集中流動性のプール 0x462609c4…b972・0x12cdded7…4a9e の flash →
  liquidationCall（担保 0xf417f5a4…851f、借入 0xb73603c5…16fb を 11064030、借り手 0x8c543b51…e9b9）。換金の記録は読めていない。+0.5527 ドル、>300 秒。
- 稼ぎ手のノート：notes/earners/2026-12-18-manta-0x2a6b8052.md（Opus は「作らない（記録だけ）」と書いている。理由は資金チェーン外・小さい）。
- 弱い根拠であること：証拠は 1 件・24 時間の清算は 2 件。plausible_evented には入っていない。

## 測定方法
fb_liq_aavefork_mantle_d9a4（同じ回。元は fb_liq_lendle_mantle）を写した（単位どうしは import しない）。変えたのは 4 点：
1. **通貨のアドレスを 1 つも書かない。** Manta の WETH・ステーブルのアドレスはリポジトリの記録に無く、私は確かめられない。
   プールの資産の symbol() を読み、WETH（18 桁）の価格を ETH の価格（ガス代用）に、USDC・USDT を目盛りの見分けに使う。見つからなければ何も数えない。
   書いてあるアドレスは市場の表の証拠にあるものだけ（テストが確かめる）。
2. 貸し手はプール自身（src 2）。Morpho・Balancer・別の Aave は置かない。
3. 換金のプールは、相手が借りるのに使った 2 つと、Manta の別の清算者（0xeaae8acf…）の 1 つから工場・通貨・手数料を読む。中継の通貨もそこから。
4. L1 に載せる分は 0.02 ドルを足す（Base の単位と同じ数字。Manta の実際の額は未確認）。塵の下限は 2 ドル、さかのぼりは約 60 日（1 ブロック約 10 秒と見た）。
- 焦げつき（担保がほとんど無い借り手）は試算せず、返済額は担保で払える分までに抑える（fb_liq_aavefork_mantle_d9a4 と同じ）。
- 契約（live/Contract.sol）と埋め込みのバイトコードは fb_liq_aave2_avax と 1 字も違わない。ガス後プラスのとき同じ形で intents を出す（minProfit は試算の利益の半分）。

## 弱いところ（正直に）
- **オンチェーンは何も確かめていない。** 中継が manta を paper で通すか、Multicall3 があるか、プールが v3 型か、証拠のプールの型、どれも最初の回で分かる。
- 相手と借り方が違う。プール自身のフラッシュは手数料があり、v2 型なら無い。相手が 2 つのプールから借りた理由（片方は換金？）も分かっていない。
- symbol() で通貨を見分けるのは、プールが上場した資産だけを見る前提。WETH という名前の資産がプールに無ければ全部 price_unreliable。
- 証拠のプールの呼び戻しが uniswapV3SwapCallback でなければ、換金つきの試算は全部 revert_no_data。
- 市場が小さい（1 日 2 件）。3 日で 1 回もプラスが出ないことは十分ありうる。

## 前後で比べる指標
- 前の値：Manta を試算する単位は 0（positive_verified 0）。相手は 24 時間で 1 件・+0.55 ドル。
- 後で測る：positive_verified、fail_by_kind の内訳、race_cum の won_race ÷（won_race＋lost_race）、earner_seen、
  pool_layout・native_asset・evidence_symbols・venue_factories・bad_debt_skipped。

## テスト
tests/test_fb_liq_aavefork_manta_2f9b.py：30 本（ネットワークなし 25 本＋anvil・solc で埋め込みのバイトコードを動かす 5 本。この回は作業場に solc 0.8.24 と anvil を置いて 30 本とも通した）。

## 結論
まだ無い（サーバーで動いてから）。market_config_bad・pool_layout v2・native_asset null のどれかなら、その時点で Opus が見る（止めるか、相手と同じ借り方の契約を作るか）。
3 日で sim_positive_step 0 なら止める。
