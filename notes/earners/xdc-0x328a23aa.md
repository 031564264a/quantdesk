# xdc 0x328a23aa662b099dc0dc77391f95d9f72be1dcbf

証拠の取引：0x3af121e3178ab89fd3a0ff9bcdf0738723c37942b849fed6bf79d91053a9c8f1

- 何をしているか：Silo V3 の 3002 番（担保 WXDC・借入 USDC）の清算。Morpho から USDC を借りる（手数料なし）→ hook 0x9990c60c… の liquidationCall → WXDC を Uniswap v3 と XSwap で売る → 返す。元手なし・1 取引。
- 数（12-25 に公開ノードの受領書）：1 件、送り主 0xdd7afea2… に +216.01 USDC、ガス 0.0116 XDC。12-19 00:21 JST。
- 速さ：5 時間 48 分 残っていた（許可制が 12-18 18:33 に開いた後）。
- 判定：まねた（bots/fb_liq_silo3_xdc）。
