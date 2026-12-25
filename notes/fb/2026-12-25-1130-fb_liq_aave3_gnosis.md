# fb_liq_aave3_gnosis（Gnosis の Aave v3 の清算）と、この回に見て閉じた候補（2026-12-25 11:30 JST、earner-fable-pc）
**本番の利益は 0。下の額は相手の受領書と読み取り。この単位の試算のプラスはまだ 0 回。**

## 仮説
型 × チェーンの表の「Aave V3 ＠ xDai（借入 約 891 万ドル）」は「止めた単位だけ：fb_hold_aavefork_gnosis」。古い paper の bot（liq_paper_aave の gnosis）が見ているはずだが、動いていないのではないか。

## 測定（12-25 11:10〜11:30、公開 RPC・tools/rpc_quick.py）
| 何を | 値 |
|---|---|
| liq_paper_aave の gnosis・spark_gnosis の数字 | 最後の更新は 12-14 17:26（shots 0・users 640）＝ 11 日止まっている |
| Aave v3・Spark（Gnosis）の LiquidationCall、直近 約 12 日（読めたのは 13 区間のうち 10） | 1 件だけ（0.0102 WXDAI の返済） |
| 同、12-04〜12-06（ブロック 49,585,000〜49,665,000） | **74 件・借り手 37 人・清算者 8 人以上**。上位は 0xb9e6b544（14 件）・0x26206edd（13 件） |
| 0xb9e6b544 の 0xf74ae7ea…（ブロック 49,622,066） | 12,225.01 WXDAI を返済 → 7.1933 wstETH。契約に **+542.72 WXDAI**、ガス 0.01504 xDAI |
| 0x26206edd の 0x48e43ad1…（49,622,089） | 1,158.54 WXDAI を返済 → 0.8965 WETH。契約に **+59.88 WXDAI**、ガス 0.0176 xDAI |
| この単位の取引を、3 件（上の 2 件と 0x67edac34…）の 1 つ前のブロックの状態で流す | 3 件とも HealthFactorNotBelowThreshold（0x930bb771）＝まだ割れていない。**3 件とも、値段が動いたのと同じブロックで取られた** |
| 37 人のうち、清算が 1 ブロックの中だけで終わった人 | 28 人 |
| 読み取り（資産 9 つ・単位 1e8・持ち高・売る道） | 過去のブロックでも読めた。wstETH→WETH→WXDAI、WETH→EURe は直のプール 3 本 |

## 結論
- **作った**：bots/fb_liq_aave3_gnosis（fb_liq_aave3_soneium の写しで設定だけ違う。共有の実行契約で送る形。tests/test_fb_liq_aavefork_shared_1224.py の UNITS に足した）。
  前：Gnosis の Aave v3 を試算する単位 0（古い bot は 11 日止まっている）。後：1。
- **期待は低い**と先頭に書いた：見た 3 件は全部、値段が動いた同じブロック。30 秒おきの見張りではほぼ負ける。この単位は race_cum で「先に出せる清算が 1 件でもあるか」を数えるためのもの。
  判定役へ：won_race が出るまで、載せる理由は無い（審査の列に急ぎでは足さない）。
- Spark（Gnosis、Pool 0x2dae5307…、借り元の手数料 0）は作っていない。12-04〜12-06 の 74 件は全部 Aave の側だった。

## この回に見て閉じた候補（作らない）
| 候補 | 数字 | 理由 |
|---|---|---|
| fb_liq_euler_multi の avalanche の 19.8 万ドルの人（no_route） | 担保 0x68088c91… は sdeUSD、借金 0xb57b2585… は deUSD | Elixir の deUSD は崩れた通貨。借金も利益も deUSD で、換金できるお金に戻らない |
| fb_liq_silo1_op の 4 人（transfer amount exceeds balance） | 担保 OP 242〜387 枚・借金 USDC 92〜145 と WETH 0.0586 | 全額しか返せない型で、担保が借金より小さい＝焦げ付き |
| fb_liq_morpho_hyperevm の売れない担保 0xd0ee0cf3…（278 回・借金 計 約 597 万ドル） | AVLT（Altura の金庫の株。元は 0xb8ce59fc…） | earner.md のふるい (b) の例そのもの（相手は自分のお金で払って持ち続ける） |
| 12-28 09:00 に満期の Base の Spectra の PT 4 個 | PT の発行 0.06〜1.41 枚（8 桁）、プールの残り 0.02〜0.10 枚。元の通貨は 0xb2000000… の 4 種類 | 元の通貨がお金の表に無い・プールが小さい。fb_redeem_spectra_pt_multi の見張りのままでよい |
| fb_keeper_mento_cdp_celo の lost_race 6 件（相手 0x34e767c1 は 5 回で 約 31 ドル） | 全部 bypass＝安定プールの下限を一時の預け入れで越える形 | 12-23 から「まねない・オーナーの判断待ち」のまま。変えていない |
| fb_peg_frxusd_eth・_v4_eth（試算のプラス 41・40 回） | 12-23 に非公開の口で 66 本出して 0 本 | 判定役が止めている。速さで負ける |

## 古い bot（liq_paper_aave）が止まって、だれも見ていなかった Pool（11:33〜11:38 に測った）
liq_paper_aave の 28 市場は全部、数字が 12-14 17:25〜17:26 で止まっている（liq_paper_morpho も 12-14 17:29、liq_paper_euler は 12-18 09:43）。
28 の Pool の番地を、動いている fb_* の unit.py と本番の liq_flash_l2 の targets.json に当てると、どこにも無いのは 7 つ（Gnosis の Aave 本体は上で埋めた）。
借金は、単位の読み方（getReserveData → 変動の借入トークンの totalSupply × オラクルの値段）で今の値を読んだ。
| Pool | チェーン | 借金（ドル） | どうするか |
|---|---|---|---|
| Aave Horizon 0xae05cd22… | ethereum | 116,859,232（0x8292bb… 1.006 億・0x40d16f… 1,385 万・USDC 243 万） | 作らない（いまは）。担保は許可された人だけが持てる RWA の通貨。受け取れるか・売れるかを確かめていない |
| ZeroLend 0x4d942924… | zksync | 335,902（WETH 13.2 万・USDC.e 9.5 万・USDT 4.8 万） | 作らない（まねる相手がいない）。12-01〜12-13（ブロック 73,150,000〜73,350,000）の LiquidationCall は 0 件。zkSync は Multicall3 の番地が違い、共有の型の写しでは作れない（fb_liq_aave3_zksync の写しになる） |
| Aave EtherFi 0x0aa97c28… | ethereum | 2,661 | 作らない（小さい） |
| Spark 0x2dae5307… | gnosis | 1 | 作らない（中身が無い） |
| ZeroLend 0x3bc3d34c…（LRT）・0x766f2127…（Base）・0x2f9bb73a…（Linea） | ethereum・base・linea | 0 | 作らない（借金 0） |

## 次に見るもの
1. 成績表の fb_liq_aave3_gnosis：accounts_known・debt_total_usd（数百万ドルに近づくか）・errors（ログの幅）・race_cum。
2. 値下がりの日に won_race が 1 件でも出るか。出なければ、判定役が止めてよい。
