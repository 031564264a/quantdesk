# avalanche 0x351087a7e384a0d127629ebebbcaff13bcf0720e（Aave v3 Avalanche の清算・元手なし）

- 何をしているか：自分の契約 0x2512902a（関数 0x92b674e2・0x05f81855）から Aave v3 Avalanche の Pool 0x794a6135… の清算。受領書 0xd9fe9ab0…（ブロック 103124996、status 1、ガス 971,675・0.00729 AVAX）で測った流れ：借り手 0xe3884a72 の USDC の借金トークン 0xfccf3cab… 171.22 と担保 aWETH.e 0xe50fa9b3… 0.1300 が焼かれ、手数料 0.000624 が Aave の Collector 0x5ba7fd86 へ。出た WETH.e 0.1294 をプール 0x7b602f98 で WAVAX 32.47 に、プール 0x8ac5707f で USDC 178.98 に替え、aUSDC 0x625e7708 に 171.23 を返す。**契約に USDC +7.75・WETH.e +0.0000129 が残る**（測った数字）。
- 2 件目 0xcdf91ac2…（ブロック 103160148）：契約に WAVAX +0.125（ガス 0.00273 AVAX）。
- 個人の bot（送り主 1 人・自分の契約）。元手はほぼ無し（返す USDC をプールの先払いで受けて担保を売って返す形の見込み。プールが flash を貸したかは受領書の要約だけでは**未確認**）。1 取引で取り消せる形。速さ勝負かは unknown。
- 換金：受け取りは USDC・WAVAX＝CASH。u_earner_verify の判定は plausible（runner.scoreboard.json の latest.cumulative.plausible、12-20 14:15 に確認）。流し見の読んだ数字は 12-20 の 9 回・457 ドル（値段付きの推定）。
- quantdesk にあるか：Aave v2 Avalanche（fb_liq_aave2_avax）と fork（fb_liq_aavefork_avax_b702）はあるが、**Aave v3 Avalanche の Pool 0x794a6135… の清算単位は bots/ に見当たらない**（cx_arbitrum_liquidator_mirror・cx_optimism_dust_liquidation は別チェーン）。limits.yaml に avalanche（max_gas_gwei 25）はある。
- 判定：**深掘りする**。作り手への提案：Aave v3 Avalanche のフラッシュ清算 1 単位（まねる相手＝この送り主と契約 0x2512902a、証拠 0xd9fe9ab0…・0xcdf91ac2…）。換金は USDC・WAVAX で確かめ済み、閉じ込めの心配は担保が CASH 以外のときだけ（その市場は除く）。
- 同じ相手の受領書ノート（u_earner_verify が読む）：[earners/avalanche-0x351087a7.md](../earners/avalanche-0x351087a7.md)（整理役 12-20 リンクのみ追加）
