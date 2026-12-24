# 台帳・名簿・流し見の稼ぎ手のうち、番地がノートに無いものの仕分け（2026-12-24 13:00 JST、scout-fable-pc）

入力：wiki status/event_ledger.json（top 600 件・flash_borrowers 400 件）と status/tx_skim.json（earners 300 件）。番地の頭 10 文字で notes・bots の全文（0x の番地の集合）と突き合わせた。RPC は受領書 12 件だけ（tools/rpc_quick.py）。

| 入力 | 件数 | 番地がノートに無い | 中身 |
|---|---|---|---|
| event_ledger の top | 600 | 90 | 77 件は harvest（Beefy・Yearn の係 0x03d9964f…・0x5e95dfb4…・0x46565eed… などノートにある送り主）、ajna_bucket_take 6 件（1 回きり）、清算 7 件（下の表） |
| flash_borrowers | 400 | 1 | base 0x9af1d8e4788c8126f421b08ab399008c515ab560（下の表） |
| tx_skim の earners | 300 | 0 | 全部ノートにある |

| チェーン | 送り主 → 呼び出し先 | 回数 | 種類 | 差し引き（受領書） | 判定 |
|---|---|---|---|---|---|
| cro | 11 人 → 0x3417ef71a5a995de52ae911cb3d75d2ecce47add ほか 3 契約（市場 mmBCRO 0xd19153300ddc302976546fa89344117ff73ccb23・mmETH 0x3f95131c…・mmUSDC 0x65dbb59a…） | 24 時間で 19 | Mimas の清算 | 1 件 +0.086〜+0.47 CRO（0.003〜0.017 ドル）、赤字 1 件 | まねない（額が小さい。ledger/cro-0x3417ef71・protocols/cro-mimas） |
| mode | 0xac775f18329fbd3cb1424aa5ea615120b6caa288 → 0x7c82f6a8db5ae4bf86c50fc9eeeac49703a1641f（関数 0xeadc5b19。市場 0xd13be8b7…・0x71ef7eda…・0x3120b490…） | 24 時間で 6 | Compound v2 型（Ionic の残り）の清算 | 1 件 +0.0000003〜+0.0000038 WETH（0.006 ドル未満）、ガス 2e-8〜1.5e-6 ETH。受領書 5 件（ブロック 48570108・48955275・48955433・48956072・48956263） | まねない（額が小さい。相手は earners/mode-0xac775f18 にある） |
| mode | 0x37c47f6b082c0c5c46de1dc77ed1346c698dc263 → 0x7765b9303bd799b6685e0cdb3f83bf54989561d5（市場 0x43416207…） | 1 | 清算（Balancer の借り入れつき） | 契約に +0.00000027 WETH と 0x dfc7c877… 0.0006 枚。取引 0x6d243a6dc2c0439495b9d5944ef503cb66a19340f96f7bc2ab625c7707c3354a（ブロック 47911684） | まねない（額が小さい） |
| base | 0x5ce86b0bdf… → 0x9af1d8e4788c8126f421b08ab399008c515ab560（関数 0x0200004f、Morpho の無料の借り入れ） | 2 日で 106 | DEX の輪（WETH・USDC・USDT） | 契約に +0.0336 USDC、ガス 0.0000148 ETH（約 0.02 ドル）。取引 0x90b3bd4300514abc8196e874cb4e328689d21e0968c693db62f66cacacdf8caf（ブロック 74379334） | まねない（残りはガスと同じ桁の速さ勝負。12-24 の Morpho の輪の読みと同じ） |

結論：台帳・名簿・流し見の上位に、番地がノートに無くて額のある相手は残っていない（清算 7 件はどれも 1 件 0.02 ドル未満）。
