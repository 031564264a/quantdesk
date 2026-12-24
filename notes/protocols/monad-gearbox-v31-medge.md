# monad Gearbox v3.1「mEDGE strategy」：線まで 0.05% の口座が 2 つ。ただし担保（Midas の mEDGE）をその場で換金する窓口が空＝いまは作らない・見張る条件つき（2026-12-24 18:24 JST、scout-fable-pc）

判定：**保留（取り手はまだいない。いまは閉じ込めになるので作らない。下の 2 つが同時にそろえば 1 件 約 2,700 ドル）**。名札 monad-d9b000e3（PC）。

- どう見つけたか：tools/scout_batch_gearbox31.py（この回に作った。読むだけ）で、Gearbox v3.1 の口座を登録簿からたどって健全度を並べた。ethereum のほか arbitrum・optimism・sonic・bsc・monad・etherlink。
- 測定（全部 tools/rpc_quick.py の公開 RPC、monad のブロック 133549446 付近）：
  - credit manager 0xd9b000e3f14ea2dd27be07859ab3ab9e0ef62dfa（name()＝"mEDGE strategy"、facade 0xda3b40392031983d2052cb04239ea8909cf6eb0f、pool 0x6b343f7b797f1488aa48c49d540690f2b2c89751、借りる通貨 USDC 0x754704bc059f8c67012fed69bc8a327a5aafb603）。借金 146,822 USDC・pool の現金 32,287 USDC・基本の年利 3.43%。paused()＝false、期限なし。
  - 担保は mEDGE 0x1c8ee940b654bfced403f2a44c1603d5be0f50fa（清算の線 86%、値段の係 1.16334403 ドル）。fees()＝（20%、清算の手数料 0.1%、清算の割引 95%）＝**取り手の取り分 約 4.9%**。
  - 借金のある口座は 4 つ：0x54523d634c424ecc58a4b34943014adeafae29c8（健全度 **1.00055**、借金 53,179 ドル・mEDGE 53,182.97 枚＝61,870 ドル）、0x7494f85ae08ece721c1d05fd49e269a23fba393d（**1.00152**、55,311 ドル・55,368.81 枚）、0x2e322e22653df30692ded41a9f92fd00eb5be374（1.0103、21,028 ドル）、0x8a43ffd285b96b17ef9ea324252ff8c7da3704cd（1.1557、20,052 ドル）。
  - 健全度の歴史（昔のブロックの eth_call、1 日＝約 286,000 ブロックで換算）：口座 0x54523d63 は 30 日前 1.00335 → 21 日前 1.00195 → 14 日前 1.00194 → 10 日前 1.0007 → 7 日前 1.00024 → **4 日前 1.00019** → 2 日前 1.00079 → いま 1.00055。借金は 30 日で 52,787 → 53,179（+0.74%＝年 約 9%）、mEDGE の値段は 1.15800 → 1.16334（+0.46%＝年 約 5.6%）で、値段は数日おきに段で上がる。**利息のほうが速いので、30 日で 0.0028 ずつ線に近づいている**（1 日 約 0.00009。値段の更新の直前がいちばん低い）。口座 0x7494f85a は 10 日前 1.00015 → 7 日前 1.00122 で借金が 56,102 → 55,262 に減った＝持ち主が自分で返している（見張っている持ち主）。
  - 入口：無関係の番地から facade.liquidateCreditAccount(口座, 宛先, [])（0x…＝liquidateCreditAccount(address,address,(address,bytes)[])）を eth_call → 0x234b893b＝CreditAccountNotLiquidatableException()。入口で人を断ってはいない（健全度の判定まで進む）。ただし割れた後に本当に通るかは未確認（公開ノードは時刻の上書きを Invalid params で断った）。
  - **換金**：mEDGE の総発行（monad）は 152,936.46 枚で、**4 つの口座の持ち分の合計と同じ**（DEX に 1 枚も無い。直近 25,000 ブロックの Transfer は読めた 1 区間で 0 件・4 区間は読めない）。口座の中から使える道具（allowedAdapters）は Uniswap V4・V3・Curve・Midas の発行・Midas の払い戻し（gateway 0x4b0e8bb928d04e5e8524a6ef6c0b9502a6cd90e9 → 本体 0x2ce347decfc8dab433c4eb6ca171747e5a82c332）。払い戻しの本体は greenlistEnabled()＝false・paused()＝false・redeemInstant は止まっていない・instantFee()＝50（0.5%）・1 日の上限 2,000 万枚。**だが本体の USDC の残高は 0.026189 USDC、liquidityProvider は 0xffff…ffff（無し）**。その場の払い戻しは今は 1 ドルも出ない（残るのは日数のかかる申し込みだけ）。
- 結論：線を割っても、取り手は mEDGE を USDC に戻せない（自分の USDC 5.3 万ドルで返して mEDGE を受け取るしかなく、受け取った mEDGE はその場で売れない）。**CLAUDE.md の「換金できないトークンが手元に残る取引は送らない」に当たるので、いまは作らない。** 元手も要る（ふるい (b) も落ちる。Morpho の無料の借り入れで USDC を借りても、同じ取引で戻せない）。
- 見張る価値がある条件（作り手が単位にするなら「待っている出来事」はこの 2 つが同時）：(1) 口座 0x54523d63 か 0x7494f85a の健全度が 1 未満（いまの下がり方なら、値段の更新の直前に数日〜2 週間で届く見込み。4 日前は 1.00019 まで来た）、(2) 払い戻しの本体 0x2ce347de… の USDC の残高が 返す額（約 5.3 万ドル）以上。そろえば、清算の multicall の中で mEDGE → redeemInstant → USDC にでき、残りは 担保 61,870 ドル × （4.9% − 0.5%）＝**約 2,700 ドル**（計算。実物の清算は 1 件も見ていない）。
- 取り手：この市場の清算は 1 件も見ていない（ログは公開ノードが広く読ませないので未確認）。Gearbox の清算の印は 12-05 の ethereum・optimism で 0 件（protocols/ethereum-gearbox-v31）。まねる相手はいない。

## ほかのチェーンの Gearbox v3.1（同じ道具、18:19 JST）
| チェーン | 管理者（configurator） | credit manager | 口座 | 借金のある口座 | 判定 |
|---|---|---|---|---|---|
| ethereum | 18 | 71 | 178 | 28（約 800 万ドル。1 未満の 3 口座は担保 0） | 作らない（protocols/ethereum-gearbox-v31） |
| monad | 5 | 21 | 488 | 4（149,570 ドル。上の市場だけ） | 保留（上） |
| bsc | 5 | 9 | 14 | 0 | 取れない（借金なし） |
| optimism | 2 | 5 | 0 | 0 | 取れない（口座なし） |
| sonic | 1 | 0 | 0 | 0 | 取れない |
| arbitrum | 0 | 0 | 0 | 0 | 取れない（v3.1 の登録なし。古い版は 12-20 に印 0 件） |
| etherlink | - | - | - | - | 読めない（未確認。調査の表では TVL 77 万ドル） |

## 追記（18:27 JST）：その場の払い戻しの現金は 60 日ずっと空
- 払い戻しの本体 0x2ce347de… の USDC の残高を、昔のブロックの eth_call で 19 点（いま・0.5・1・2・3・4・5・6・7・9・11・14・17・21・25・30・40・50・60 日前）読んだ：**19 点とも 0.03 USDC**（読めない点 0）。その場の払い戻し（redeemInstant）に現金が入っていた時は 1 点も無い。
- gateway 0x4b0e8bb9… の USDC は 3 日前まで 0、2 日前から 58.17（口座 0x2e322e22… の申し込み分が数日かけて払われた＝日数のかかる払い戻しは動いている）。
- なので上の「見張る条件 (2)」は、過去 60 日に一度も満たされていない。**判定を「保留」から「作らない（換金できない担保。待っても条件がそろう見込みが薄い）」に下げる。** 割れた口座を取れるのは、USDC を自分で出して mEDGE を受け取り、数日かかる払い戻しを待てる人だけ（元手 5.3 万ドル・1 取引で終わらない）。
- 残す価値があるのは道具（tools/scout_batch_gearbox31.py）：同じ読み方で、担保がその場で売れる市場に線の近い口座が出たら候補になる。この回は ethereum の 25 口座（WETH・wstETH・frxUSD、健全度 1.02 以上）と monad の 4 口座だけで、該当なし。

## 追記（18:29 JST）：残りのチェーン（同じ道具）
plasma：管理者 9・credit manager 27・口座 271（読めない 1）・借金のある口座 0。hemi：管理者 1・credit manager 8・口座 4（4 つとも読めない＝未確認）。berachain：管理者 1・credit manager 0。avalanche：管理者 2・credit manager 0。base・unichain・katana・hyperevm：AddressProvider が無い。lisk・etherlink：読めない（未確認）。**借金のある v3.1 の口座は ethereum 28・monad 4 だけ。**
