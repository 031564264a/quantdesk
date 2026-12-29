# xdc 0x328a23aa662b099dc0dc77391f95d9f72be1dcbf

証拠の取引：0x3af121e3178ab89fd3a0ff9bcdf0738723c37942b849fed6bf79d91053a9c8f1

- 何をしているか：Silo V3 の 3002 番（担保 WXDC・借入 USDC）の清算。Morpho から USDC を借りる（手数料なし）→ hook 0x9990c60c… の liquidationCall → WXDC を Uniswap v3 と XSwap で売る → 返す。元手なし・1 取引。
- 数（12-25 に公開ノードの受領書）：1 件、送り主 0xdd7afea2… に +216.01 USDC、ガス 0.0116 XDC。12-19 00:21 JST。
- 速さ：5 時間 48 分 残っていた（許可制が 12-18 18:33 に開いた後）。
- 判定：まねた（bots/fb_liq_silo3_xdc）。
- （12-30 追記）12-18 18:33 に開いた中身：清算できる人の名簿を入れ替えたのではなく、同じ取引で許可の係（PLC）6 個を止めた（`setEnabled(false)`）。同じ仕組みの係の工場は 13 チェーンにある。同じ時期の Silo の解除 4 回（Arbitrum・Avalanche・Sonic 12-18、Ethereum 12-19）では、自分が先に取れた額は読めた範囲で 0（notes/coverage/liq_release/C-morpho-silo-euler.md）。
