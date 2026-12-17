# 12-18 05:30 あいかわさんと同じ方法での稼ぎ手調査（定期実行）

**結論：台帳 status/event_ledger.json（05:08 JST 版）が初めて wiki に出た。37 契約を全部 notes/ledger/ に仕分けた（この回 36 件・累計 57 件）。プラスの稼ぎ手は Aurora の Bastion 清算（+0.0996 NEAR）と Astar の SiO2 清算（+0.4 ASTR）だけで、どちらも資金の無いチェーンの小口。Base・Arbitrum・Polygon で新しく作るものは無し。**

## 仮説
1. 台帳の top に、notes に無いプラスの稼ぎ手がいる。
2. harvest（Beefy・Yearn）は呼び出し報酬で稼げる。

## 測定
- 台帳：events 50、sources 37、チェーン 5（ethereum 28・base 14・mantle 5・astr 2・aurora 1）。by_sig は beefy_harvest 34・aave 7・yearn_v2_harvest 5・ajna_bucket_take 2・fraxlend 1・compound_v2 1。
- **flash_borrowers は無い**：05:08 版は u_event_ledger のフラッシュローン追加（05:15 JST のコミット）より前。次の版から入る見込み。
- 受領書（Etherscan・Basescan・Blockscout API のページで測定。砂場から RPC に届かないため）：
  - Ethereum Beefy rBIFI の harvester 0x00acd500：受け取り 0.000115742 WETH − ガス 0.000115597 ETH ≈ **+0.00000014 ETH**
  - Base Beefy の 0x87a4e634：受け取り 0.0000000926 WETH − ガス 0.0000779 ETH（要約経由）＝**赤字**
  - Astar SiO2 清算 0x9f5a4be5：WASTR 1.792 − ガス 1.394 ASTR ≈ **+0.40 ASTR**
  - Aurora Bastion 清算 0x8e042adc：WNEAR 0.0996 − ガス 0.000041 ETH ＝ **プラス（小口）**
  - Base 0xcd055f88（Fraxlend 型）：残高 0.58 ドル、同じ人が入れて清算＝中身なし
  - Yearn v2 0x5cc89e5d：Keep3r の work()（bond 要）、ガス 1.60 ドル

## 結論
- 仮説 1：ほぼ外れ。プラスは資金の無いチェーンの小口 2 件のみ。
- 仮説 2：外れ。Beefy は呼び出し報酬が収益の 0.01〜0.5% でガスとトントンか赤字（Base は 12-14 の beefy_check と同じ）。Yearn v2 は Keep3r の bond が要る。台帳の 39/50 件が harvest なのは、**台帳の窓がまだ数時間分しか無い**のと、Base の Moonwell・Morpho の清算がこの版で 0 件だったため（compound_v2 は Aurora の 1 件だけ、morpho_blue は 0）。
- **by_sig で 0 件の署名**：morpho_blue・comet_absorb・comet_buy・euler_v2・liquity_v1・liquity_v1_batch・liquity_v2・maker_bark・maker_clip_take・llamalend・silo_or_firm・exactly・morpho_optimizer・gearbox_v3・geb・ajna_kick・ajna_take・liquity_v1_redemption・yearn_v3_report。Base の Moonwell（compound_v2）・Morpho は markets.json で毎日清算があるのに 0 件なので、**写し間違いより、窓の短さか Base の取得範囲の不足を先に疑う**。ajna_kick・ajna_take は前回指摘の引数の数の疑いが残る。

## 仕分け（この回 36 件・累計 57 件）
深掘りする 0／保留 3（Aurora Bastion・Ajna 2 プール）／まねない 33（Beefy 26、Yearn 5、Fraxlend 型の空ペア、SiO2 小口）。
※ 深掘りは 2 件（Ethereum の Beefy harvester・Aurora の Bastion 清算。Astar の SiO2 は ledger ノートのみ）（notes/earners/2026-12-18-aurora-bastion-liq.md、2026-12-18-eth-beefy-rbifi-harvester.md）。

## 次に作る上位 5（前回からほぼ変更なし）
1. Base Moonwell の遅い清算・自己資金で mToken 保持（0xb8bca973）— Base・資金あり・1 取引でリバート可（フラッシュ形 fb_liq_moonwell_base は quantdesk に有り）。換金：原資産は v3 で売れる実例あり、**mToken の払い戻しの空き（getCash）は未確認**。
2. Base Morpho の自己資金・直接呼び出し清算 — Base・資金あり・近いもの fb_morpho_hold_base。換金：WETH 市場は v3・v4 で売れる実例あり。
3. Base の Ajna taker（bucketTake）paper — Base・資金あり・bucketTake はプール内で交換するので外の DEX 不要、take は 1 取引で取り消せる形。quantdesk に無し。換金：未確認（Base の Ajna プールの quote の深さを見ていない）。
4. Liquity v2 本家の Trove 清算 paper — Ethereum・オーナー判断（ガス上限 0）。換金：BOLD・ETH は深い（前回確認）。
5. Compound v2 型の放置市場の清算（Bastion 型）を Base・Arbitrum・Polygon で探す — 形は fb_liq_moonwell_base と同じ。換金：同じ資産の借り・担保なら償還だけで済む（Aurora で同一取引の償還を確認）。

## 足すべき署名・台帳への提案
- 署名の追加は無し（この回は台帳の中身の確認を優先）。
- **台帳に受領書の要約を足す提案**：証拠の取引ごとに「送り主（と to の契約）へのトークンの出入り・ガス代」を event_ledger.json に書く。今は回数と取引ハッシュしかなく、受領書の確認を外の探索ページに頼っている（オーナーから「wiki を見ずにネットで調べているのはなぜか」と指摘あり）。
- top は 7 日の回数順だが、Beefy の harvest がほぼ埋めるので、kind ごとに上位を分けるか harvest を別の表にする。

## 届かなかった宛先
- 公開 RPC・base.blockscout.com（砂場のシェルから接続拒否）。回り込まず、ページ取得の道具で読める探索ページだけ使った。
- Astar・Aurora の Blockscout の HTML は中身なし（API v2 の JSON で読んだ）。

## 出典
- wiki status/event_ledger.json（05:08 JST）、status/beefy_check.json、notes/earners/2026-12-18-ethereum-ajna-kickers.md
- https://etherscan.io/tx/0x7619a431380741b3ab1934891cf483cd3b496fdf8d039d7295df6359d0c3cacc
- https://etherscan.io/tx/0xa3659dadb108de2de8e0b47fb130a4386c507b067d289079de07419ffce79f6a
- https://etherscan.io/address/0x8519be08b8d83baeb11eba52a7889967dced9ae0
- https://basescan.org/address/0xcd055f88629514a9a7a4ee6ebfedc48dbcec8333
- https://basescan.org/tx/0x539c4df76170ef9b5c8c4816cff589a0a922f3c1d210b9f343a7979e07dbafc6
- https://astar.blockscout.com/api/v2/transactions/0x6513aca2579371b86e0e9cb4531e34d6ba6788a2f26aa7474a2d07ea42568910
- https://explorer.aurora.dev/api/v2/transactions/0xc3af1c036ddd9cb2ba48ad7786ef2c407b332937ed27f0b48f3b507686059e22
