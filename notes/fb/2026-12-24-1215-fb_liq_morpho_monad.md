# fb_liq_morpho_monad：数えるだけの単位に、契約（live/）と試算を足した（2026-12-24 12:20 JST、builder-fable-pc）

Monad の Morpho Blue 0xd5d960e8c380b724a48ac59e2dff1b2cb4a1eaee、貸す通貨 USDC 0x754704bc059f8c67012fed69bc8a327a5aafb603。
まねた相手 0xce6b76eb09571147bfc033ae97f895874f53f510、証拠の取引 0x1096d07374eecd705c464ad7f0bf97598e5a4aafcbe411837a1dbe0fd1e7d8ea。
前のノート：notes/fb/2026-12-24-0825-fb_liq_morpho_monad.md、相手のノート：notes/earners/2026-12-23-monad-morpho-liquidation.md。

## 仮説
相手は Morpho の清算の中で担保を売って返している。同じ売り場（Uniswap v3 のプール）を 1 つ通すだけの契約（Base の本番の MorphoLiquidator と同じもの）で、
WMON の市場は同じ取引で USDC に戻せる。WETH・WBTC は Uniswap v3 が浅いので小口だけ。

## 測定 1：相手の受領書（12-24、`tools/rpc_quick.py monad` で eth_getTransactionReceipt・eth_getTransactionByHash）
| 取引 | ブロック | 市場（担保） | 返済 USDC | 売り場 | 残り USDC | ガス |
|---|---|---|---|---|---|---|
| 0x1096d07374eecd705c464ad7f0bf97598e5a4aafcbe411837a1dbe0fd1e7d8ea | 127,986,596 | 0x409f2824（WETH 4.4979） | 6,316.60 | 0x264123a9…670e（3.311 WETH → 4,848.43）、Uniswap v4 0x188d586d…ea8e（1.015 WETH → 1,480.25）、v4 で 0.172 WETH → MON 31,846 → Uniswap v3 WMON/USDC 0x659bd0bc…a9da（250.84） | 262.92（4.16%）→ 0x7f21763b…1c62 | 0.296 MON |
| 0x043f71f983c7d3e1d9d1ef39438bb3e8081228996ecd22b167976e806b5f6743 | 127,987,381 | 0xcaa68590（WMON 294,302） | 1,975.95 | v4（1,134.81）・0x63e48b72…53f2（103.51）・Uniswap v3 0x659bd0bc（833.60） | 95.96（4.86%）→ 0xf3a19251…da57 | 0.473 MON |
| 0x465ce4902b58306f21b216967d5394b9f8cd1601cf5e67373ea6b389eafd3d04 | 127,987,477 | 0xcaa68590（WMON 78,568） | 520.19 | Uniswap v3 0x659bd0bc（141.18）・v4（420.85） | 41.85（8.0%）契約に残る | 0.290 MON |

- 0x1096… は Morpho の FlashLoan で USDC 6,334.98 を先に借りている（印 0xc76f1b4f…）。Uniswap v4 の Swap の印（0x40e9cecb…）が 2 件、v3 の Swap（0xc42079f9…）が 1 件。
- 優先手数料：gasPrice 103.67 gwei・基本 100 gwei → 3.67 gwei × 2,856,007 ガス = 0.0105 MON（約 0.0001 ドル）＝ 残り 262.92 USDC の 0.01% 未満。**手数料の競りではなく、値段の更新と同じブロックに入る速さの勝負**（相手のノート：大きい 5 件中 4 件が同じブロック）。
- 残りは 1 件 41〜263 USDC ＝ 0.05 ドルの線より上（live/ を付けてよい大きさ）。

## 測定 2：市場と売る道（12-24 12:10〜12:20、公開ノード・最新のブロック）
idToMarketParams・symbol()・decimals() と Uniswap v3 の工場 0x204faca1764b154221e35c0d20abb3c525710498 の getPool（プール 0x659bd0bc の factory() と一致）で確かめた。
| 市場 | 担保 | LLTV | 借金 | Uniswap v3 のプール（0.3%） | プール ÷ オラクル | 道 |
|---|---|---|---|---|---|---|
| 0x58532a6e…f464 | strUSD 0x683fb58e…5d20（18 桁） | 86% | 8,621,777 AUSD | 無い | — | **無し（未確認）** |
| 0x093bd940…3439 | PT-USDat-14JAN2027 0xa08a69ab…c147（6 桁） | 91.5% | 7,312,810 USDC | 無い | — | **無し（未確認。Pendle の出口が要る）** |
| 0xe35c5abc…8899 | WBTC 0x0555e30d…2b9c（8 桁） | 86% | 34,880 USDC | 0xb0b083e0353f7df4d5ee1c812ea8c6960c080373（USDC 974 枚・浅い） | 1.0013 | 小口だけ |
| 0x51efed9d… | XAUt0 0x01bff417…1071（6 桁） | 77% | 29,549 USDC | 残高 100 枚ほど＝無いのと同じ | — | **無し** |
| 0xcaa68590…aa13 | WMON 0x3bd359c1…433a | 77% | 13,739 USDC | 0x659bd0bc4167ba25c62e05656f78043e7ed4a9da（USDC 175,502 枚・WMON 3,629 万枚） | 0.9978 | **あり（相手と同じプール）** |
| 0x409f2824…311d | WETH 0xee8c0e9f…1242 | 86% | 7,981 USDC | 0x25ef1a210ff55bcee9f8fee979aaff6bd1be5bf1（USDC 464 枚・浅い） | 0.9994 | 小口だけ |

## 測定 3：本番と同じ取引の試算（公開ノードの最新のブロック。仮の番地に契約のコード、Morpho の借り手の持分のスロットを state override で書き足して「上限の 1.01 倍の借金」にした。値段・プールは本物）
| 市場 | 借り手（担保は本物） | 返済 USDC | 残り USDC | ガス | 純益 |
|---|---|---|---|---|---|
| WMON | 0x7f8be726…24a2（55,697 WMON） | 362.79（全部） | 26.02（7.2%） | 618,363 × 102 gwei = 0.063 MON（0.0005 ドル） | **26.02 ドル** |
| WMON（上限の 0.99 倍） | 同じ | — | 「position is healthy」で取り消し | — | — |
| WBTC | 0xb395b707…7375（0.0868 WBTC） | 3,549.6 と 1,064.9 は SwapShort。355（1/10）で通る | 7.96 | 651,978 | 7.96 ドル |
| WETH | 0x4e97b551…7034（0.5106 WETH） | 678.7〜135.8 は SwapShort。22.6（1/30）で通る | 0.58 | 710,413 | 0.58 ドル |
- 単位の関数（evaluate・best_size・mon_usd）そのものを、rpc を公開ノードに差し替えて動かした結果（MON の値段は 0.00838 ドル）。
- 借り手は作り物（持分を書き足した）なので、**純益は「いま割れたらこう取れる」の試算で、実現ではない**。本当に割れている人は今は 0 人（nearest は hf 1.154）。

## 作ったもの
- `bots/fb_liq_morpho_monad/live/Contract.sol`：Base の本番 MorphoLiquidator と 1 字も同じ（fb_liq_morpho_katana と同じ）。owner だけ・利益が minProfit 未満や換金不足は全部取り消し・利益は USDC で owner へ・元手なし。
- `live/live.yaml`：guarantor atomic_revert・entry liquidate・chains [monad]・args_monad [Morpho]。
- `unit.py`：割れた人を試算（返済の大きさ 6 通り）→ ガス代を引いて 0.05 ドル以上なら positive・依頼。minProfit は試算の半分とガス代の 1.5 倍の大きい方。同じ状況は 300 秒出し直さない。道の無い市場は今までどおり数えるだけ（open_unpriced・fail_kind no_route）。
- `live/ai_live.py`：CASH に monad（WMON＝price・USDC＝usd）、NATIVE_CG に monad。
- テスト `tests/test_fb_liq_morpho_monad.py`：15 件（前 9 件）。anvil のにせの Morpho・プールで、試算と本物の送信の利益が 1 単位まで同じ・owner 以外は不可・最低利益に 1 足りなければ取り消し・浅いプールで 1/4 に下げる・呼び返しを他人が叩いても通らない。スキップ無し。

## 前後の数字
| 指標 | 前（12:01 の成績表） | 後 |
|---|---|---|
| 試算できる市場 | 0 / 13 | 3 / 13（WMON・WBTC・WETH。借金の合計 56,600 USDC ＝ USDC 建ての 0.77%） |
| 割れたときの純益の試算（作り物の借り手） | 無し | WMON 26.02・WBTC 7.96・WETH 0.58 ドル |
| 契約 | 無し | あり（未審査） |
| テスト | 9 件 | 15 件 |
| さかのぼり 1 回の区間 | 40（4,000 ブロック） | 120（12,000 ブロック。持ち時間 40 秒で切れる） |
| 借り手・見えている借金 | borrowers 6・debt_usd_seen 2,842,260 ÷ 市場の借金 約 1,834 万（USDC 740 万＋AUSD 1,094 万）= 15.5% | 未測定（サーバーで次の成績表の debt_seen_ratio を見る） |

## 結論
- WMON の市場は相手と同じ売り場で 1 取引で USDC に戻せる。契約つきで出した。ただし値段で割れる清算は同じブロックで取られる（60 秒おきでは遅い）。取れる見込みは利息で割れる人・相手の残り。
- 借金の 99% を占める PT-USDat・strUSD の市場は道が無く、数えるだけのまま。

## 残ったこと
- **借り手の集め方**：借金の約 85% の借り手をまだ知らない。原因はさかのぼりの遅さ（中継の monad は 1 回 100 ブロック。12:01 までに 811,158 ブロック、底まで 2,000 万ブロック）。BACK_CHUNKS を 40 → 120 にした（残り約 1,920 万ブロック ÷ 1 回 12,000 ≒ 1,600 回 ≒ 27 時間。前は約 80 時間）。公開ノード rpc4.monad.xyz は 1,000 ブロックずつ読めるので、中継の上限を上げられれば 10 倍速い（中継の設定は作り手の範囲外）。大口は 2 市場（PT-USDat・strUSD）に固まっているので、requests/rpc でその 2 市場の Borrow を読んで SEED_POSITIONS に足すのが早い。
- PT-USDat（Pendle）と strUSD の出口（相手がまだ居ない＝清算の証拠が無い）。WBTC・WETH の大口用に、相手の売り場 0x264123a9b96cc1193944cc25c188f1bd3dfa670e（ルーター 0x8121ee960066e4344a213f9ac7502395502aee7a）と Uniswap v4（0x188d586ddcf52439676ca21a244753fa19f9ea8e）の呼び方。
- NATIVE_CG の "monad"（CoinGecko の名前）と、Monad の中継で閉じ込めの確認（eth_simulateV1・debug_traceCall）が通るかは未確認。WRAPPED_NATIVE に monad は足していない（作り手の範囲外。WMON の値段が引けなくても利益は USDC なので影響は小さい見込み）。owner の MON の残高は未確認。
- 利息の分：hf は前回の更新からの利息を足していない（わずかに高く見る）。利息だけで割れる人を 60 秒より早く見つけるには、katana の単位の with_interest・cross_in を写す。
