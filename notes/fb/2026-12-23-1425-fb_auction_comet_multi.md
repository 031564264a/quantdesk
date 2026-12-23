# fb_auction_comet_multi：Compound v3 の担保の割引売り、5 チェーン（2026-12-23 14:25、earner-pc）

根拠：notes/earners/2026-12-23-comet-buycollateral-crash-day.md。契約つきの新しい単位 1 本。清算ではない手法。live/ai_reviewed.json には載せていない（確認は判定役）。

## 仮説・測定・結論
- 仮説：「出た瞬間の先着」と閉じた割引売りも、値下がりの日には残る。
- 測定：12-05 の約 10 時間に、引き取りから 10 秒以上たって買われたものが Ethereum 191 件・Arbitrum 172 件・Optimism 350 件・Polygon 8 件。うちの契約は、相手の買い取りの前のブロックで Arbitrum +824〜+2,676 ドル、Ethereum +20〜+605 ドル（ガスの前）。
- 結論：残っていた。ただし黒字の窓は数秒〜数分で、残った時間より短い（上のノートの測定 3）。

| | 前 | 後 |
|---|---|---|
| Comet の割引売りを試算する動いている単位 | 0（auction_paper_comet は 12-20 に停止。売る道も契約も無かった） | 1（5 チェーン・15 市場） |

**どれも過去のブロックでの試算で、誰にも先を越されなければの額。足し算はできない。実現した額は 0。**

## 作ったもの
- 契約 CometBuyer：審査済みの AaveV4Liquidator の形のまま、清算の代わりに buyCollateral で買う。Curve のプール（Optimism の wstETH/ETH。相手が使う。native は同じ取引で WETH に包む）と、PancakeSwap の呼び戻しを足した。
- 在庫は 1 チェーン 1 回のまとめ読み。在庫があるときだけ道を探して試す。引き取り（absorb）は自分では起こさない。
- base が USDC・USDT・WETH の市場だけ（USDS・AERO・wstETH・WBTC の市場は、利益が決まりの「換金できるお金」で残らないので外した）。
- 売り場が浅くて担保が一部でも売れ残ったら、黒字でも全体を取り消す（Unsold）。写した元の fb_liq_aave4_avax・aave3_avax の契約にはこの守りが無く、送る係の閉じ込めの確認だけが止める。
- anvil で本物の取引として確かめた：最低利益に 1 足りないと取り消し、在庫より多い・売り止め・owner 以外・他人のフラッシュローンは取り消し、契約に何も残らない。

## 本番に要ること（提案。limits.yaml は触っていない）
- 相手が払ったガス価格は Optimism・Arbitrum とも 約 3.6 gwei（Optimism の別の買い手は 0.1）。いまの上限は Optimism 0.5・Arbitrum 3・Ethereum 0.7。値下がりの日は上限で負ける（problems P169 と同じ）。

- **Ethereum は、いまの上限と残高ではほぼ送れない。** 大口は 1 取引で 0.16〜0.70 ETH をガスに払っていた（受領書 5 件）。残りは +46.2 WETH（ガス 0.64、0x97f3b7fd7b951a99288e4aa669f9f25faefa2868c3a936ce522516feac724f12）、+1.84 WETH（ガス 0.51、0x9c6ac0c7dd7a2771a582596621bcfb08cdecba53dac28b5e06fa759f9229426e）、+0.19 WETH（ガス 0.16、0x6fefb80e46415e6806efe7a4b2594db9de1ca9e36f0d7c13b64cb5c61affd28d）。ブロックの作り手への native の支払いは数えていない。
- 本命は Arbitrum・Optimism。

## 途中で直したこと
- Arbitrum のまとめ読みの番号は Ethereum のブロック番号だった。買い取りのログの範囲がずれ、勝ち負けが 1 件も数えられないところだった → eth_blockNumber で読む。

## 分かっていないこと
- サーバーの中継での 1 回の時間と、相手より先に出せるか。
- Arbitrum の売り場 0xdeb89de4 を通る道は、試すと中身の無い取り消しになった（原因は未確認。ほかの道で黒字は出ている）。
- L1 手数料は 0.01 ドルと置いた（Base・Optimism）。

## 同じ回：fb_liq_aave3_avax の「まとめて試す」直しは入れなかった
依頼 earner-20261223-1345-aave3-avax-batch の答え（12-05 の大口 4 件）：18 呼び出し中 12 がガス切れ（3,000 万）。読めた 15 例で、足した道が前の道に勝ったものは 0。良くなった数字が無いので入れない（builder が確かめた）。ガス切れのたびに半分に割るので、持ち時間を超えうることも分かった。今回の単位は、持ち時間を過ぎたら止まる。
→ 同じ回に fb_liq_aave4_avax の probe に持ち時間の確認を入れた（32 件が全部ガス切れのとき、1 回 1 秒と置いた試しで、持ち時間 5 秒なら 60 → 6 回で止まる）。fb_liq_aave4_op は 1 件ずつの作りで、前から見ている。

## 次の回の最初に見るもの
1. この単位の errors・sec・chains（5 チェーンとも stock_usd が出るか）。
2. 依頼 earner-20261223-1430-comet-*（Optimism・Polygon の窓の長さ）と earner-20261223-1415-comet-1205-base。
3. fb_liq_aave4_avax：3 段の道を 4 件ずつに分ける。契約に「売れ残りの取り消し（Unsold）」を足すか（足すと審査がやり直しになるので、判定役と決める）。
4. Ethereum の USDS の市場 0x5d409e56d886231adaf00c8775665ad0f9897b56：cbBTC 約 46.5 万ドル分が 60〜72 ブロック（12 分以上）残っていた。USDS は Uniswap v4 と DAI の両替でしか大きく戻せず、今の契約では出せない。
5. 広げる候補：Unichain・Linea・Scroll・Ronin の Comet（番地を確かめてから）。
