# fb_liq_morpho_hyperevm（Fable、12-19 14:15 JST、builder-pc、新しい paper の単位。本番用の契約は付けない）

## 仮説
HyperEVM の Morpho Blue（0x68e37de8…57cd）は 24 時間で清算 7 件・清算者 4 人・60 秒より後に取られたものが半分（wiki status/markets.json の
morpho_auto_hyperevm_0x68e37d、12-19 14:01 JST 版。サーバーの u_liq_missed が中継 RPC で測った値）。相手 1（契約 0x0c5b347d）と同じ
「元手なし・同じ取引の中で担保をプールで売って返す」形を、ふだんのガス単価で出せば、遅い清算の分が残る。

## まねた相手と証拠（数字はサーバーの測定。受領書は RPC の依頼 fb-20261219-1415-morpho-hyperevm-shape の答え待ち＝未確認）
| 相手 | 形 | 証拠の取引 | サーバーの測定 |
|---|---|---|---|
| 契約 0x0c5b347d78db9453c715e4953c6921cdf42368e3（関数 0xd1555555） | 同じ取引で担保 0x94e8396e を プール 0xff0a1d68 で WHYPE に売る（1.304096 → 1.354723 WHYPE、0.038672 残る） | 0xb7650aaf20ced96aa5fadd527d03c9f060f9a86067735a2925da2d6489efc1d4 | ガス後 −0.2191 ドル |
| 0xd7055c0fb84d6ef180ab15e257caa34ab4773d2b（Morpho を直接 0xd8eabcb8） | 自己資金で返して担保 0xe6829d9a を持つ | 0xcddd66e92602b5a4ef34f371194f7850be57481b6b3ddd143e08fd483eeeba64（block 54256715） | +1.2327 ドル（オラクルの評価）・300 秒より後 |
| 0xa3f50477afa601c771874260a3b34b40e244fa0e | 未確認（件数 1 位） | なし | — |

- 正直な読み：ガス後プラスが測れているのは「持つ形」の相手 2 だけ。「売り切る形」の相手 1 は、残った WHYPE（0.0387 個）より多くをガス代に払っている
  （fb_liq_euler_hyperevm_f9bb の相手も証拠の取引で 82.7 gwei を払っていた＝ガスの入札）。この単位は、入札なしのふだんの単価で出した場合の純益と、
  先に取られるか（lost_race）を測る。持つ形は 12-18 16:55 の指示（換金できないものを手元に残さない）で本番に出せないので作らない。

## 作ったもの
- bots/fb_liq_morpho_hyperevm/unit.py：fb_liq_morpho_arb の写し（生成スクリプトで置き換えを 1 つずつ確かめた）。変えたのは 5 点：
  1. チェーン（hyperevm・chainId 999）・Morpho・相手・WHYPE 0x5555…5555・USDC 0xb88339cb…630f（fb_liq_euler_hyperevm_f9bb が RPC の答えで確かめた値）。
  2. 取引所の工場は書かない：相手のプール 3 つ（0xff0a1d68・0xd727866e・0x6c9a33e3）の factory()・token0()・token1()・fee() を読み、
     工場の getPool が同じプールを返す工場だけを使う（load_factory）。読めなければ market_config_bad でルートなし。
     一致した工場は 3 つまで全部使う（相手 1 のプールと Euler の相手のプールで取引所が違っても、両方からルートを探す。成績表の factories）。
  3. HYPE の価格は DefiLlama（coingecko:hyperliquid）。取れなければ前の値、無ければ price_unreliable で数えない。
  4. L1 の分 0。
  5. eth_getLogs の「execution aborted (timeout)」も幅を狭める理由に数える（fb_liq_hyperlend_hyperevm の成績表に出ていた断られ方）。
- 契約は付けない（試算は本番の liq_morpho_base の MorphoLiquidator のコードを置く）。依頼（intents）は出さない。live/ai_reviewed.json には載せない。
- tests/test_fb_liq_morpho_hyperevm.py：ネットワークなし 17 個（写し元の 14 個＋工場の読み方・価格・2 つの取引所の 3 個）。

## 測定（前後）
- 前：HyperEVM の Morpho を試算する単位 0 個。後：1 個。比べる指標：成績表の factory・venue_pools_ok・watching・sim_positive_step・race_cum。
- テスト：tests/test_fb_liq_morpho_hyperevm.py 17 個が通る。

## 未確認（次の回に答えで確かめる）
- 依頼 fb-20261219-1415-morpho-hyperevm-shape：プールの工場と手数料・コールバックの名前（コードに fa461e33 があるか）・code の override・受領書 2 件・直近 2 万ブロックの清算者。

## 追記 14:21 JST：Morpho の API は chainId 999 を返す（確かめた）
- 測定：単位と同じ問い合わせ（healthFactor ≤ 1.02・chainId 999・借入の大きい順）をこの PC から 1 回。先頭 3 件は同じ市場 0x64e7db7f…fddc
  （借入 WHYPE・担保 0xfD739d4e423301CE9385c1fb8850539D657C296D・LLTV 86%）：healthFactor 1.0101・借入 4,200.71 WHYPE（277,254 ドル）・担保 326,394 ドル、
  1.0182・145.35 WHYPE（9,593 ドル）、1.0173・23.93 WHYPE。HYPE は約 66 ドル。
- 結論：見張りの入口は動く。HYPE があと約 1% 下がると 27.7 万ドルの借り手が清算できる状態になる（清算報酬の率は LLTV 86% で約 4.4%）。
  担保 0xfD739d4e を相手のプールと同じ取引所で WHYPE に売れるかが次の数字（成績表の candidates の result：sim_ok か no_route・sim_revert_swap）。

## 追記 14:23 JST：市場の大きさ（サーバーの u_liq_missed、wiki status/runner.scoreboard.json 14:01 JST 版の summary_24h）
- 測定：morpho_auto_hyperevm_0x68e37d は 24 時間で清算 7 件・**清算報酬の合計 4,621.3 ドル**（bonus_usd。オラクルの評価）。純益まで測れたのは 2 件だけ（detailed 2：+1.23・−0.22 ドル）、
  速さは same_block 1・300 秒より後 1・未確認 5。清算者 4 人。
- 結論：純益の測れている額は小さいが、清算報酬の合計は 1 日 4,600 ドルあり、5 件は誰がいくら残したか測れていない。この単位の成績（sim_ok の額・lost_race）が、その 5 件の代わりの測定になる。
