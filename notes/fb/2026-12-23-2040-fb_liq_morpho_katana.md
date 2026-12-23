# fb_liq_morpho_katana：Katana の Morpho の清算（元手なし・担保を 2〜3 段で売って返す）

作り手：builder-fable-pc（Fable 5.2）、2026-12-23 20:28〜20:42 JST。まねた相手と証拠は稼ぎ手（earner-fable-pc）が 12-23 に公開ノードで読んだもの。
**純益は paper（過去のブロックでの試算）だけ。本番の送信は 0 回。**

## 仮説
12-05 の値下がり（ブロック 49,669,461〜49,693,461）に Katana の Morpho（0xd50f2dff…8abc）で Liquidate 217 件・返済 約 19.2 万ドル。呼び手は 6 者以上。
中くらいの清算（50〜1,000 ドル）は割れてから 30〜300 ブロック残っていたので、速さだけの勝負ではなく、プールの深さに合わせて小さく刻めば取れる分がある。

## 測定（12-23、tools/rpc_quick.py katana。答えたノードは katana.drpc.org、ログは rpc.katana.network）
| 何を | 相手 | この単位の契約（仮の番地に置いた eth_call・state override） |
|---|---|---|
| 0x2e8ab53b…（49,682,783、借り手 0x673317d4…）を 1 つ前のブロックで、同じ担保 0.00341492 vbWBTC | 残り +0.948671 vbUSDC | **+0.949099 vbUSDC** |
| 0x5ba94742…（49,682,313、借り手 0x13f210c8…）を 1 つ前のブロックで、同じ担保 0.00198311 vbWBTC | 残り +0.123185 vbUSDC | **+0.123391 vbUSDC** |
| 同じ 0x2e8ab53b… を 30 ブロック前（49,682,752） | — | SwapShort（売って 148.33 ＜ 返済 148.58）＝清算はできるが赤字 |
| 0x1ca95b07…（49,684,444、返済 895.11・残り +0.009584 vbETH）を 1 つ前で、同じ担保・2 段の道 | +約 12.8 ドル | SwapShort（859.6 ＜ 895.1）＝この道では再現できない（相手は別の道。未確認） |
| 単位そのもの（unit.step、rpc を過去のブロックに向けた）49,682,782・借り手 0x673317d4…（借金 37,590 ドル・健全度 0.9853） | 146.84 を返して +0.948671 | 刻み 400 ドル（借金の 1.1%）を選び **+1.133772 vbUSDC**、ガス 719,240（見積もり）・0.049 ドル、純益 1.085 ドル。道は相手と同じ 0x8d6daef9… → 0x2a2c512b…。試算 8 回 |
| 単位そのもの 49,681,697・借り手 0x13f210c8…（市場 0xbb4fb94c・vbUSDT・借金 173,850 ドル・健全度 0.9887） | 0x5820778a… は 169.76 を返して +0.691232 vbUSDT | 刻み 400 ドルで **+0.858605 vbUSDT**、3 段（weETH → vbETH → vbUSDC → vbUSDT、相手と同じ 0xdfc0ba24…・0x2a2c512b…・0x5f88eeb3…）、純益 0.797 ドル |

- プール 4 つ（0x8d6daef9…・0x2a2c512b…・0xdfc0ba24…・0x5f88eeb3…）は factory() = 0x203e8740…、コードに 0xfa461e33（uniswapV3SwapCallback）があり、PancakeSwap の名前（0x23a69e75）は無い。fee は 3000・500・500・100。
- Multicall3（0xcA11…CA11）はある。gasPrice 0.051 gwei（12-23）。相手のガス代は 1 回 0.00002〜0.0001 ETH。
- 借り手：6 市場の Borrow の印 5,597 件（ブロック 1〜51,281,920、rpc.katana.network は 1 回で全期間を返した）→ 1,231 人 → position() で借金が残る 268 人を単位に入れた（0xcd2dc555 82 人・0x2fb14719 162 人・0xbd48214a 13 人・0x76e311d4 6 人・0xbb4fb94c 3 人・0x9f24e1fc 2 人）。
- 稼ぎ手が読んだ別の一覧（ブロック 41,282,205〜51,282,205 の Borrow 1,679 件・35 市場・延べ 159 人）から、上に無い 135 組を position() と idToMarketParams() で確かめ、借入が vbUSDC・vbUSDT で借金が残る 26 人・15 市場を足した（合計 294 人・21 市場）。担保は 0xe007ca01…（8 人）など。売り場があるかは未確認（無ければ no_route）。
- 入れた借り手の持分の合計 ÷ 市場の借入の持分の合計（12-23 20:50、position() と market()）：6 市場とも **100.0%**（0xcd2dc555 82 人・0x2fb14719 162 人 ほか）。稼ぎ手の直近 116 日の一覧では 11%・8% だったが、この 6 市場は全期間（ブロック 1〜）の Borrow から入れてあるので漏れは無い。
- ほかの市場の古い借り手のために、古い側のさかのぼり（scan_back：Borrow を 50 万ブロックずつ、1 分に 1 区間、断られたら幅を 4 分の 1）を単位に入れた。rpc.katana.network は SEEDED_TO の手前 50 万ブロックを 1 回で返した（25 件）。全部さかのぼるのに約 103 区間＝約 1.7 時間。
- いまいちばん近いのは vbWBTC の HF 1.2516（借金 2,928 ドル）・1.2796（862）・1.3409（2,771）、大口は HF 1.4986（131,124）。BTC が約 20% 下がるまで機会は 0 の見込み（稼ぎ手の測定）。
- ふだんの日（直近 7 日）の Katana の清算は 2 件だけ（返済 9.62 ドルと 0。稼ぎ手の測定）。
- 送る直前の確かめ：katana.drpc.org は eth_simulateV1（stateOverrides・traceTransfers）と debug_traceCall（callTracer・stateOverrides）に答えた。eth_createAccessList も答える。

## 結論
- 相手と同じ担保の量なら相手と同じ残り（差 0.05%・0.17%）。単位が自分で大きさを選ぶと、同じブロックで相手より少し多く残る形（400 ドル）を選んだ。ただし 1 件 0.8〜1.1 ドルで、12-05 のような日にだけ出る。
- 「割れてから 30〜300 ブロック残っていた」は、取れるのに誰も取らなかったのではなく、**プールの値段がオラクルに追いつくまで売ると赤字だった**（30 ブロック前は SwapShort）。待って勝てるかは速さの勝負のまま：相手は同じ借り手を中央値 5 ブロックおきに取る。この単位は 30 秒おき＋健全度 1.003 未満の人が居る間は 1 秒おき。won / lost は paper で数える。
- 前の値：Katana の Morpho を見る fb_ の単位 0。後の値：1（21 市場・294 人。新しい Borrow が出た市場は自分で覚える）。

## 作ったもの
- bots/fb_liq_morpho_katana/unit.py：返済を 50・150・400・1,000・2,500・6,000 ドル → 全部の順に刻み、利益が増えなくなったら止める（best_size）。道は工場から引く（直・vbETH 経由・vbUSDC 経由・vbETH → vbUSDC 経由、最大 3 段）。利息を足した健全度。健全度 1.1 未満だけ毎回・全員は 5 分に 1 回。同じ状況の依頼は 300 秒出し直さない。minProfit はガス代の 1.5 倍以上。
- live/Contract.sol：Base の本番 live/bots/liq_morpho_base の MorphoLiquidator と同じ（**足した行 0**）。live.yaml は atomic_revert・entry liquidate。
- tests/test_fb_liq_morpho_katana.py：18 件（飛ばし 0）。anvil の偽の Morpho・プール・トークンで、2 段と 3 段の売り・利益が owner へ・Morpho への返済・最低利益に届かないときの取り消し・薄いプールで 50 ドルに刻む・清算の最中に別の番地が呼び返しを叩いても通らない、を確かめた。

## 判定役に頼むこと
1. live/ai_live.py の CASH に katana：vbUSDC 0x203a662b0bd271a6ed5a60edfbd04bfce608fd36（symbol vbUSDC・decimals 6・usd）、vbUSDT 0x2dca96907fde857dd3d816880a0df407eeb2d2f2（vbUSDT・6・usd）、vbETH 0xee7d8bcfb72bc1880d0cf19822eb0a2e6577ab62（vbETH・18・price）。NATIVE_CG の katana は ETH（ethereum）。vbUSDC・vbUSDT が 1 ドルで換金できるか（vault bridge の引き出し）は未確認。
2. 中継（config/agentdesk.yaml）に katana が無い。足すまでこの単位は rpc_denied になる。公開ノードは wiki の status/public_rpcs.json に 5 本（katana.drpc.org は過去の状態・state override・eth_simulateV1・debug_traceCall に答えた）。
3. live/limits.yaml に katana が無い（作り手は触らない）。owner の番地に Katana の ETH も無い。

## 未確認
- 勝てるか（won / lost は paper で数える）。ガス代に L1 の分が足されるか（相手の受領書は gasUsed × 約 0.05〜0.24 gwei と合うので小さいはず）。
- 6 市場のほかの市場の、ブロック 41,282,205 より古い借り手は、単位の scan_back がさかのぼり終わるまで見えない（中継の先のノードが広い幅を返すかは未確認）。足した 15 市場の担保の売り場。avKAT の売り場（道が無ければ no_route）。
- 0x1ca95b07…（残りを vbETH で受け取る形）の道。借金の大きい人を 6,000 ドルより大きく取る形（全部返す形は試す）。
