# 作った：fb_liq_aave3_xlayer（X Layer の Aave v3 の清算。12-23 20:05 JST、earner-fable-pc）

数字は公開 RPC（tools/rpc_quick.py、読むだけ）。下の額は過去のブロックでの試算で、未実現。

## 仮説
X Layer（中継名 okb）の Aave v3 は、どの単位も見ていなかった（earners/2026-12-23-xlayer-aave-liquidation）。18:23 の判定は「保留（速さの勝負）」だったが、
ガス代がほぼ 0（0.02 gwei、1 件 約 0.0002 OKB）で、割れた次のブロックで取られた大口が 1 件ある。審査済みの契約をそのまま使えるなら、作る手間は小さい。

## 測定
1. 市場：Pool 0xe3f3caef…f116、資産 13（USD₮0・USDG・xBTC・WOKB・xETH・xSOL・xBETH・xOKSOL・GHO・PT-USDG 2 つ・USDC・USDe）。flashLoanSimple の手数料 0.05%。
2. 売り場：相手のプール 0x6e18cebf（USDG/xETH、fee 500、工場 0x4b2ab38d＝Uniswap v3 型）。いま USDG 約 125 万・xETH 約 503。
3. **再現（state override の eth_call、ブロック 77655415＝相手 0x62f1f1cc の取引 0x13930736… の 1 つ前）**：

| 道 | 返済（USD₮0） | この単位の契約の利益（USD₮0、ガスの前） |
|---|---|---|
| xETH → USDG（0x6e18cebf）→ USD₮0（0x0cbe0dbe、fee 100） | 6,278.56（全部） | **+372.69** |
| 同上 | 半分 | +192.73 |
| 同上 | 1/5 | +78.63 |
| xETH → USD₮0 の直のプール 3 つ（fee 100・500・3000） | どの大きさも | 通らない（浅い） |

   相手 0xa1018068 の 0xb754acf5…（+597.24 USDG）は、1 つ前のブロックでは健全（HealthFactorNotBelowThreshold）＝同じブロックで取られた。前のノートのとおり。
4. 送る直前の確かめ：公開ノードで eth_simulateV1・eth_createAccessList は通る。debug_traceCall は 403。中継（サーバー）では未確認。

## 作ったもの
- `bots/fb_liq_aave3_xlayer/unit.py`：fb_liq_aave3_linea の写し。変えたのは市場の設定（Pool・通貨・相手のプール・工場）、ログの幅（2,000 → 100 ブロック）、
  さかのぼり（1 回 3,000 ブロック）、SyncSwap と tickSpacing の工場を聞かないこと。借り手の一覧は前もって入れていない（0 人から自分で集める）。
- `live/Contract.sol`：fb_liq_aave3_linea（12-23 03:00 に判定役が確かめたもの）と 1 文字も変えていない。`live.yaml` は okb 用。**審査前**。
- テスト 29 件（anvil・solc の分も飛ばさず通った）。

## 前の値・後の値
X Layer の Aave v3 を見る単位 0 → 1。過去の 1 件で +372.69 USD₮0（1 つ前のブロック。先を越されなければの額）。いまの機会・勝率は未測定。

## 判定役・オーナーへ
1. `live/ai_live.py` の CASH・NATIVE_CG に okb が無いので、今は送られない。足すなら WOKB 0xe538905cf8410324e03a5a23c1c177a474d59b2b（18 桁・price）と
   USDC 0xb6ceceab302e2e4948951ee7843fc24e92933061（6 桁・usd）。symbol()・decimals() は公開 RPC で確かめた。CoinGecko・DefiLlama での名前は確かめていない。
2. **利益は借金の通貨で残る。** この市場の借金はほぼ USDG（0x4ae46a50…）と USD₮0（0x779ded0c…）で、どちらも決まりの一覧（ラップした native・WETH・USDC・USDT・DAI）に無い。
   今の契約のままでは、送れるのは USDC の借金の清算だけになる。USDG・USD₮0 を一覧に入れるかはオーナーの判断。入れないなら、利益を同じ取引で USDC に替える 1 段を
   契約に足す（新しい行になるので審査が要る。プールは USDG/USDC 0xbb9a35f7・USDC/USD₮0 0xeeeb3c1f がある）。
3. KMS のアドレスの OKB の残高は未確認（デプロイ代・ガス代）。

## 未確認・次の回の最初に見るもの
- 成績表の fb_liq_aave3_xlayer：runs・errors・borrowers（さかのぼりが進むか。中継でも 100 ブロックずつか）・sec・fail_kind。
- race_cum：30 秒ごとでは 1 ブロック 1 秒の市場に遅い。lost_race ばかりなら、見張りの間を詰めるか、割れる前に値段から先回りして用意する形にするかを数字で決める。
- 答え：earner-20261223-1835-xlayer-aave-crash・-calm（ふだんの日の件数と残る時間）。
