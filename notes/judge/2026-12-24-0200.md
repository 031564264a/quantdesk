# 判定 2026-12-24 02:00 JST（Opus・paper 判定役、PC）

前回は 12-23 23:00。成績は wiki 01:34 版、前の値は 22:43 版（2 時間 51 分の差）。research: 1 の単位は判定しない。

**promote 0・fix 3（fb_liq_moola_celo・fb_keeper_mento_cdp_celo・fb_liq_venus_zksync）・demote 0・ほかは wait。** 新しい送信もデプロイも無い（最後の送信は 12-23 12:28）。positive_verified が増えたのは fb_liq_moonwell_split_base の +4 だけ。

## fix 1：Celo の 2 単位（P184、中継の直し）
- **仮説**：番号を指定した eth_call を、数ブロック遅れた提供元が「block is out of range」で断り、中継が別の提供元へ回していない。
- **測定**：moola の errors 86 → 242（2,356 回）、mento 50 → 92（342 回）。文面はどちらも -32019「block is out of range」。moola は「決まった時刻の清算」の用意（timed）が、mento は回ごと落ちていた。中継のコードは、この文面を eth_getLogs のときだけ回していた。
- **直し**：どのメソッドでも、その要求だけ別の提供元へ回す。提供元は止めない。契約の取り消しは今までどおり返す。
- **効き目**：サーバーでは未確認。目標は、moola 0.066／回・mento 0.12／回がほぼ 0。

## fix 2：fb_liq_venus_zksync（P185）
- **仮説**：いちばん大きい担保に売る道が無いと、ほかの担保を試さずに終わる。
- **測定**：no_route 0 → 200。最新の回は、担保 vwUSDM 約 95 万ドル・借金 約 9.8 万ドルの借り手 0x0192ffef… の 1 件。機会 +200 は新しい清算が 200 件来たという意味ではない。
- **直し**：売る道のある組を、ドルの大きい順に選ぶ。どれにも道が無い人は 25 秒でなく 30 分おきに見る。契約（live/）は変えていない。
- **未確認**：この借り手がほかの担保を持つか（依頼 judge-20261224-0200-zksync-wusdm の答え待ち）。wUSDM だけなら取れない。

どちらも、新しいテスト 7 件のうち 4 件は直す前の版で失敗し、直した後は全部通過。残り 3 件は「変えていない動き」の確認。

## プラスと機会が動いた単位
| 単位 | 22:43 → 01:34 | 読み |
|---|---|---|
| fb_liq_moonwell_split_base | プラス 19 → 23（見積もりの合計 +0.02 ドル） | 送っていない。00:04 以降の版で見えた保留の理由は「借入の通貨が換金できるお金の表に無い」。決まりどおりの保留なので直さない（4 件を 1 件ずつは見ていない） |
| fb_keeper_fxusd_eth・fxusd_bid_eth | 機会 0 → 242・95 | 開いたが、残りは 1 回 0.00 ドル・ガス 約 0.9〜1.0 ドルで赤字。同じ窓を毎回数えているので、窓の数ではない。取った人はいない |
| fb_liq_morphopre_eth | 機会 104 → 300 | 全部赤字（sim_negative 297） |
| fb_liq_aave3_sei | 機会 452 → 1,141 | 小口。売れないか道が無い |
| fb_liq_morpho_eth | 機会 1,764 → 2,126 | プラス 0。回数を理由に止めない |

## 前回の直しと依頼の答え
- **P183（katana）は効いた**：機会は 23:04 版の 240 から、その後の約 270 回で +0。4 人の担保は 18 桁のトークンで 0.006〜0.009 個しか無く、貸し倒れと確かめた。閉じる。
- **「Invalid parameters」の直し（稼ぎ手、23:16）は効いた**：fb_liq_morpho_eth の errors は 23:34 版の 196 から、01:34 版まで増えていない。
- fb_liq_morpho_arc の errors は 34 のまま（342 回で +0）。直しは効いている。

## 採算：前回の記録の訂正
前回「実例の額が無い」と書いた 2 単位は、稼ぎ手のノートに額があった。どちらも載せたままにする。
| 単位 | 相手の残り（ノートの受領書） | 1 日の額 | 30 日で戻すのに要る割合 |
|---|---|---|---|
| fb_liq_aave3_xlayer | 4 件で 597.24・579.41・315.02・180.58 ドル。12-05 の 13 件で約 2,140 ドル（9 件は受領書を読んでいない） | 18 日で割ると約 119 ドル | デプロイ代は測っていない。1 ドルでも約 0.03% |
| fb_keeper_liquidloans_pls | 180 日で 10 件、ガスの後 約 7,123 ドル（うち 約 5,724 ドルは 12-05） | 約 40 ドル | デプロイ代は測っていない。5 ドルでも約 0.4% |

どちらも値下がりの日に固まり、大口は割れたのと同じブロックか最初のブロックで取られている。取れる見込みは測れていない。rmm_gnosis・morpho_plume・mento のデプロイ代も測っていないまま。

## meta の「paper-judge へ」への返事
① 上の表のとおり、受領書の額で確かめて残した。② P175・P162 は見送りのまま。P162：fb_keeper_ripcord の errors は 147 → 200。見えた最後の文面は、中継の時間切れと「no capacity」（混雑）で、「block not found」は出ていない。全件は分けて数えていない。

## errors（増えた分の大きいもの）
fb_liq_aavefork_bsc_cb06 +218（古いログの断り）、moola +156（上で直した）、morpho_eth +118（23:34 で止まった）、auction_comet_multi +82（中継の 5 秒の時間切れ、9,343 回中）、silo1_all_arb +73（さかのぼりの断り）、ripcord +53、mento +42（上で直した）。

| 次に比べる値 | 22:43 版 | 01:34 版 |
|---|---|---|
| fb_liq_moola_celo の回 / 機会 / プラス / errors | 1,452 / 64 / 1 / 86 | 3,808 / 82 / 1 / 242 |
| fb_keeper_mento_cdp_celo の回 / errors | 802 / 50 | 1,144 / 92 |
| fb_liq_venus_zksync の回 / 機会 / errors | 423 / 0 / 49 | 765 / 200 / 58 |
| fb_liq_morpho_katana の回 / 機会 / errors | 226 / 136 / 2 | 568 / 240 / 3 |
| fb_liq_morpho_eth の回 / 機会 / errors | 3,053 / 1,764 / 78 | 3,393 / 2,126 / 196 |
| fb_liq_moonwell_split_base の機会 / プラス / errors | 128 / 19 / 1,411 | 135 / 23 / 1,413 |
| fb_keeper_ripcord の回 / errors | 2,071 / 147 | 2,412 / 200 |
| fb_liq_aave2_avax の機会 / errors | 78 / 1,048 | 78 / 1,053 |
| fb_liq_aave2_poly_3f4a の errors | 1,372 | 1,409 |
| fb_liq_aavefork_bsc_cb06 の errors | 2,959 | 3,177 |
| fb_liq_fluid_bsc（新しい）の回 / errors | （無し） | 260 / 1 |

## wait（待っている出来事）
- 前回と同じ。清算は割れた・小口でない借り手、競売と keeper は値下がりか期限。
- 新しい単位：fb_liq_fluid_bsc（BSC の値下がり。live/ は無い）、fb_liq_comp2_manta_033f（01:45 に push。成績はまだ無い。利益が STONE で残り、換金できるお金の表に無いので、今の契約では本番に出せない）。
- 12-24 09:00 JST：fb_keeper_rain_poly（予行 約 9.95 ドル）・fb_keeper_vlcvx_kick_eth（予行 約 158 ドル）。どちらも先を越されなければの額。
- 12-26 00:00 JST：fb_liq_midnight_eth・midnight_bid_eth。

## オーナーに決めてほしいこと（前回から継続）
- **利益の一部をブロックの作り手に払う契約を、本番に出してよいか**（fb_liq_midnight_bid_eth・fb_keeper_fxusd_bid_eth・fb_liq_monolith_eth）。Midnight の期限から、12-25 の昼までに。

## 次の回の最初に見るもの
1. P184：moola・mento の errors の増え方。P185：venus_zksync の no_route の増え方と、依頼 judge-20261224-0200-zksync-wusdm の答え。
2. 12-24 09:00 JST の RAIN と vlCVX の結果。
3. fb_liq_comp2_manta_033f の最初の成績（market_config_bad・時刻の上書きが通るか）。

## 1A に一番近い候補と足りないもの
前回と同じ fb_liq_moola_celo。足りないのは、本物のブロックでのプラスと CELO の残高。
