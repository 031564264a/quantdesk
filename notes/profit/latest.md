# 利益が出ない要因 1・2・6 の直し（2026-12-20 13:40 JST、会話の Opus）

オーナー指示「切り分けて、あと 1 と 2 を改善して。1 は全ての bot に」。前の回は notes/profit/2026-12-20-0410.md。

## 要因 6：Morpho の本番 bot（liq_morpho_base）の試算の失敗の切り分け
前（wiki status/live_liq_morpho_base.stats_send.json、12-20 13:30）：候補 26,580、試算成功 34、試算プラス 0、試算の失敗 209,638、
後回し（sim_deferred）546,406、見込みの最大 3,489 万ドル、他人の清算 255 件のうち見張りの外 145。

| 見つけたこと | 根拠 | 直し |
|---|---|---|
| 作り物の市場（オラクルの値段だけ高い担保）の借り手が「清算できる・見込みが大きい」に見え、見込みの大きい順に毎ブロックの 4 秒の枠を使い切っていた | best_potential_usd 34,891,606。同じ型の市場は notes/earners/base-0x0b1fa504.md（担保 15,000 個で USDC 2,000 万を借りている） | API の担保の USD とオラクルで計算した担保の USD が 3 倍以上違う借り手は試さない（skip_fake_oracle）。試す順は「失敗の少ない順 → 見込みの大きい順」 |
| 他人の清算のログを読む幅が 400 ブロックを超えると中継が断り、読む位置が進まないので幅が広がり続け、他人の清算を読めなくなっていた | last_error「log range 573 needs more than 40 chunks of 10」 | 1 回に読む幅を 400 ブロックまでにした（LOG_SPAN_MAX） |
| 失敗の理由を 60 文字で切っていて、data の無い失敗（65,441 回）と提供元のエラーが区別できなかった | revert_by_kind の `{"code": 3, "message": "execution reverted"` | JSON で読み、nodata・rpc:<code>・Panic の番号に分ける（revert_kind） |
| 「他人が使ったプールが自分のルートに無い 897 件」は、金利モデル（AdaptiveCurveIrm 0x4641…2687 の BorrowRateUpdate、0x7120161a）をプールと数えていた | 15 件中 14 件にこの契約。本物のスワップは v4（PoolManager 0x4985…2b2b）・v3・LI.FI | スワップのイベント（v2・v3・aero・v4・balancer）だけをプールとして数える。スワップの無い清算（手持ちの資金・担保を持つ）は copied_no_swap |

## 要因 2：遅くても取れた額の数え方（bots/u_liq_missed・tools/wiki_digest.py）
前（status/markets.json、12-20 13:30）：遅くても取れた額の合計 18,750.73 ドル／全体の純益 18,833.84 ドル。うち 18,711 ドルは BSC の 1 市場。

| 見つけたこと | 根拠 | 直し |
|---|---|---|
| BSC の aave_auto_bsc_0xe29a55 の「遅くても取れた 18,711 ドル」は、清算した側に実際に残った額が約 1 ドル | tx 0x605d03f9…：見込み 5,427 ドル、残ったのは WBNB 0.0016。tx 0x103eb4d7…：残ったのは 1 wei | 受領書の kept を値段で USD にし（kept_usd）、見込みの 2 割未満なら slow_unrealized に分けて、遅くても取れた額と狙う点数から外す |
| morpho_ethereum の 296 ドルは、手持ちの資金で清算して担保を持ったままの Safe の 1 取引 | フラッシュローン 0・スワップ 0 | フラッシュローンもスワップも無い清算は slow_self_funded に分ける |
| 同じ取引が証拠に 2 件並ぶ・同じ清算を 2 つの市場の読み手が数える | 0xe7ab246d… が 2 件 | 証拠は取引ごとに 1 つ。同じ（チェーン・取引・ログの番号）は最初の市場だけで数える |
| 市場の点数が見込みの純益をそのまま使っていた（BSC の市場が 6,860 点で 1 位） | wiki_digest.markets | 点数は上の 2 つを引いた純益で出す |

## 要因 1：同じブロックで送る（全部の本番 bot）
| bot | 前 | 後 |
|---|---|---|
| liq_flash_l2（Aave 系 15 市場） | ブロックが閉じた後に 0.5 秒おきに見る。気づいてから送るまでに順に約 10 回の呼び出し（借り手の資産 2・経路の試算 数回・値段 1・ガス 2・見積もり 1・nonce 1） | Base は Flashblocks の「pending」（200ms ごとの確定済みの途中の状態）で HF と試算を読み、200ms おきに見る。値段とガスはブロックごとに 1 回。ガスの上限で払っても黒字なら見積もりを待たずに送る。本番は最初に通った組み合わせで送る。気づいてから送るまでの時間を lat_ms_recent に残す |
| liq_morpho_base | ブロックごとに 0.3 秒おき | Base の pending でオラクルの値段を 200ms おきに読み、変わったらすぐ試算。ガスはブロックごとに 1 回 |
| AI の単位（ai_live、qd-ai-exec） | 依頼を 5 秒おきに拾う | 1 秒おき。ただし単位は runner の最短 30 秒ごとに動くので、同じブロックには届かない（下の「残り」） |
| 中継 | pending も他の提供元に回り、最新のブロックと同じ値が返っていた | config に base_flashblocks（https://mainnet-preconf.base.org、pending: true）。pending を指す呼び出しはそこへ、空いていなければ待たずにふつうの提供元へ（pending_fallback で数える）。ふつうの呼び出しはそこを使わない |

- 割り込みではない：確定して並んだ取引の後の状態を読むだけ（先回り・挟み込みはしない）。損の上限は変えていない（フラッシュローンは足りなければ取り消し、ガスの上限は前と同じ）。
- pending を受け付けない答えが返ったら、その bot は自分で latest に戻り、理由を pending_off に残す。

## 残り
- AI の単位（fb_*）は runner の最短 30 秒ごとなので同じブロックは無理。速さが要る市場は liq_flash_l2 の市場の表（targets.json）に 1 行足すのが近道。
- Arbitrum（250ms ごとのブロック）・Polygon は pending の窓口が無い。Polygon の公開の取引待ちの列を読むのは「並ぶ前の取引を見て動く」になるのでしない。
- 1 日後に比べる：Morpho の試算成功・試算プラス・skip_fake_oracle・liqs_seen、liq_flash_l2 の pending_checks・lat_ms_recent・試算プラス、markets.json の slow_catchable_net_usd。

## 入れた後（12-20 14:00 の同期、13:45 に再起動して 15 分）
| 指標 | 前 | 後 |
|---|---|---|
| Morpho：見込みの最大（best_potential_usd） | 34,891,606 ドル | 3.89 ドル（作り物の市場を外した。skip_fake_oracle 5,700） |
| Morpho：清算できると見える借り手（liquidatable_now） | 173 | 98 |
| liq_flash_l2 base：pending で見た回数（15 分） | 0 | 1,836（base@aave_auto 2,163） |
| 中継：base_flashblocks | — | 6,141 回・平均 48ms・エラー 0。ただし 1 秒 10 回の上限で 4,375 回ふつうの提供元に戻った → 上限 20・本番だけに |
- Morpho の pending_checks はまだ 0：ブロックごとの試算が 2 秒を超え、毎回「新しいブロック」の枝に入っている。作り物の市場を外して試算が減れば動き出す見込み。1 日後に見る。

## 追加（12-20 16:30）：AI の単位も同じブロックに届くように（オーナー指示「全ての bot が同じブロックに届くようにして」）
- 前：本番に契約がある AI の単位（live/ai_deployed.json）も runner の最短 30 秒ごと。成績表の書き出しは 60 秒ごと、送る係は 1〜5 秒ごと。依頼が送る係に届くまで最大 約 95 秒かかっていた。
- 後（runner/runner.py・live/ai_live.py）：
  - 本番の単位は、自分のチェーンに新しいブロックが来るたびに動かす（前の回が終わっていれば）。専用の 16 本の枠で動かし、ほかの単位の 12 本の枠は取らない。
  - 依頼は回が終わった直後に runner/intents/<単位>.json に書く（依頼が無い回は空にする）。
  - 送る係は 0.05 秒ごとにファイルの更新を見て、変わればすぐ送る。成績表より新しい依頼のファイルを優先する。
  - 送った記録に intent_age_ms（依頼ができてから送るまで）と intent_head（依頼を作ったブロック）を残す。
- 1 回にかかる時間（12-20 16:15 の last_sec）：moonwell_base 6.9 秒・moonwell_split_base 3.9・aavefork_arb 5.0・aave2_poly 17.0・euler_arb 1.2・redeem_base 3.6・aave_mantle 1.9・aavefork_mantle 1.0・avax_b702 1.8・hyperlend 14.9・aave2_avax 2.9・bsc_cb06 3.7・euler_hyperevm 2.0。
  ブロックの間隔（Base・Polygon・Mantle・Avalanche 約 2 秒、BSC 約 0.75 秒、HyperEVM 1 秒、Arbitrum 0.25 秒）より長い単位は、1 回の中身を軽くしないと同じブロックには届かない。入れた後の fast_runs と last_sec で測る。
- 気をつけること：本番の単位の RPC の呼び出しが 10〜30 倍になる。中継の paper レーンの断り（denied）と提供元の残りの枠を見る。

### 入れた後（16:45 の同期、16:30 に再起動して 15 分）と、遅い 3 本の直し
| 単位（チェーンのブロック間隔） | 前：1 回の秒数・回数 | 後：1 回の秒数・15 分の回数 |
|---|---|---|
| fb_liq_aave_mantle（Mantle 2 秒） | 1.87 秒・60 秒ごと | 0.14 秒・352 回 |
| fb_liq_aavefork_mantle_d9a4（Mantle 2 秒） | 0.95・60 秒ごと | 0.52・351 回 |
| fb_liq_euler_arb_0a1e（Arbitrum 0.25 秒） | 1.23・60 秒ごと | 0.58・692 回 |
| fb_liq_aavefork_arb（Arbitrum 0.25 秒） | 5.01・60 秒ごと | 0.82・677 回 |
| fb_liq_moonwell_split_base（Base 2 秒） | 3.92・30 秒ごと | 1.62・246 回 |
| fb_liq_moonwell_base（Base 2 秒） | 6.89・30 秒ごと | 4.38・128 回 → さかのぼりを 30 秒に 1 回に |
| fb_liq_aave2_poly_3f4a（Polygon 2 秒） | 16.97・30 秒ごと | 4.73・142 回 → さかのぼりを 30 秒に 1 回に |
| fb_redeem_base_6b29（Base 2 秒） | 3.56・60 秒ごと | 4.58・107 回 → 稼ぎ手の受領書の読みを 30 秒に 1 回に |
- 中継：paper の断り 26・research 362（15 分）。paper の中継の中の平均 141ms。今のところ枠はあふれていない。
- Arbitrum はブロックが 0.25 秒なので、0.6〜0.8 秒の回は 2〜3 ブロック後になる。同じブロックは中継を通す限り届かない（中継の往復だけで 50〜250ms）。

### 遅い 3 本を直した後（17:15 の同期、17:00 に再起動）
| 単位 | 直す前（16:45） | 直した後（17:15、last_sec は最後の 1 回） |
|---|---|---|
| fb_liq_moonwell_base（Base 2 秒） | 4.38 秒 | 1.69 秒 |
| fb_liq_aave2_poly_3f4a（Polygon 2 秒） | 4.73 秒 | 0.46 秒 |
| fb_redeem_base_6b29（Base 2 秒） | 4.58 秒 | 2.20 秒（まだブロックより少し長い） |
| ほか（arb・mantle・split_base） | 0.14〜1.62 秒 | 0.04〜1.04 秒 |
- 中継の paper の断りは 28（増えていない）。送る係は動いているが、この 15 分は依頼が無かった（sent 0）。
