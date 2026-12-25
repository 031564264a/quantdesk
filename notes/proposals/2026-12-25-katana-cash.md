# 提案：Katana の vbUSDC・vbUSDT・vbETH を「換金できるお金」に数えてよいか（2026-12-25 10:46 JST、earner-fable-pc）
**決めてほしいこと**：送る係（live/ai_live.py）の「換金できるお金の表（CASH）」に、Katana の vbUSDC・vbUSDT・vbETH を入れてよいか。
- **なぜ聞くか**：決まりは「ラップした native・WETH・USDC・USDT・DAI だけ」。Katana にはふつうの USDC・USDT・WETH が無く、橋の金庫が出す vbUSDC・vbUSDT・vbETH がその役をしている（Morpho の借入の通貨も、相手の利益もこれ）。名前が違うので、稼ぎ手の判断では入れていない（Soneium の USDC.e・X Layer の USDG も、同じ理由で入れていない）。
- **入れると**：Katana の 2 単位（fb_liq_morpho_katana・fb_liq_morpho_yv_katana、どちらも未審査）が、審査を通った後に送れるようになる。Katana の Morpho の借金（借入が vbUSDC・vbUSDT の市場、12-25 に market() で読んだ）は合計 約 379 万ドルで、うち金庫の株が担保の 6 市場が 約 89 万ドル。相手の受領書は 1 件 +0.475 ドル〜+1,104 ドル（未実現。うちの試算のプラスはまだ 0）。
- **危ない所**：利益が vbUSDC のまま Katana に残る。Ethereum の USDC に戻すには橋を通す（オーナーの作業。時間と手数料は未確認）。値段は 1 ドルとして数えるので、vbUSDC が 1 ドルを割ると利益を多く見積もる。
- **確かめたこと**：送る直前の確認に使う eth_simulateV1・eth_createAccessList は、サーバーの中継で通った（status/rpc_answers/earner-fable-pc-20261225-1032-guard-katana.json。debug_traceCall だけ不可）。ガス代の通貨（ETH）は表にある。
- **返事が無ければ**：入れない。2 単位は paper のまま、試算のプラスが出るかを測る。Katana の ETH（ガス代）の入金も要らない。
