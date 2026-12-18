# fb_liq_euler_hyperevm_f9bb（Fable、12-18 16:00 JST、builder-pc、新しい paper の単位＋本番用の契約）

定期の bot 作り。実資金なし・送信なし・鍵なし。live/ai_reviewed.json には載せていない。種類は清算（Euler v2、HyperEVM）。この回の新しい単位はこれ 1 つ。

## 前の回の RPC の依頼の答え（サーバーが中継の research レーンで読んだ。wiki status/rpc_answers/、答え 12-18 15:30 JST）
- **fb-20261218-1550-euler-hyperevm**：清算人の契約 0x57685c9d77cb356fdb3c1c26e89301d8545ac393 の証拠の取引
  0x4d482ef52967a16648d62b920d711fa9b152a51a561e40934b54403ad9c594a4（ブロック 54159430、成功、送り主 0xe40f7de154c04c774b207289b5fed1c3a77984b6、関数 0x88118e0f、
  ガス 1,015,053・ガス代 0.083943 HYPE・ログ 32）。ERC20 の出入り：
  - プール 0x6c9a33e3b592c0d65b3ba59355d5be0d38259285：USDC（0xb88339cb…630f）−1,884.195100・WHYPE ＋28.270747
  - 借入 vault 0xf9bb65e113418292d1a3555515fbd64637a0be18（symbol eUSDC-4、asset() = 0xb88339cb…630f、totalBorrows 5,635.39 USDC）：USDC ＋1,877.134149
  - 担保 vault 0x23bf20b4d6e280eaca58826a541c9ee5401bd357：資産 0x5748ae79…5562 を −27.416789（持分 27.416789 が燃えた）
  - プール 0xd727866efc12da4b80ab3c3f9aef90eb80026364：0x5748ae79 ＋27.416789・WHYPE −28.270747
  - **清算人の契約：USDC ＋7.060951**（1,884.195100 − 1,877.134149）
  - 清算人のコードには 0xfa461e33（uniswapV3SwapCallback）・0x23a69e75・0x2c8958f6 の受け口がある＝プールから先に受け取って後で払う形。
  - ガスの単価 = 0.083943 ÷ 1,015,053 = **82.7 gwei**（fb_liq_hyperlend_hyperevm が読むふだんの eth_gasPrice は 0.1 gwei）。HYPE 63.21 ドル（同じ単位の native_usd）でガス代 約 5.31 ドル → **純益 約 ＋1.75 ドル**。
- **fb-20261218-1550-euler-bsc**：BSC の 0xbafa52e3 は Euler の vault ではない（asset()・symbol() がリバート）。直近 2 万ブロックの「Liquidate」は 1 件（tx 0x2429f92c…0490、ブロック 139968117）で、
  indexed が 3 つ（2 つ目は USDT 0x55d39832…7955）・額は 0.66 と 0.73（18 桁）＝別のプロトコルの端数。0x3ac88afb（eWBNB-5、借入 76.4 WBNB）・0x7a455f66（eBTCB-4、借入 0.29 BTCB）は
  Euler の vault だが、この範囲の清算のログは依頼していなかった。**BSC は作らない**（資金のあるチェーンでなく、清算者も未確認）。台帳の「euler・bsc・0xbafa52e3」は署名の取り違え（偵察役・改善ループへの申し送り）。
- **fb-20261218-1555-exactly-optimism**：exaUSDC 0x6926b434（asset = USDC 0x0b2c639c…ff85、Auditor 0xaeb62e6f…027e）の liquidate を仮の送り主 0x…0fbe01 から eth_call →
  **revert 0x095bf333 = InsufficientShortfall()**（Base は 0xfa5cd00f NotAllowed だった）。**Optimism の Exactly は誰でも清算を呼べる。** ただし Liquidate のログ 5 本は
  中継の提供元が 403（API key is not allowed to access blockchain）で読めず、清算者・純益は未確認。清算は台帳で 7 日 1 件。→ 依頼 fb-20261218-1600-exactly-op-logs を出した。答えで清算者が閉じていれば次の回に作る。

## なぜこれか
- 受領書で「元手なし・1 取引で閉じる・USDC が残る」が確かめられ、13 日 31 件（1 日 2 件強）起きていて、清算者が 1 者だけ。これまで HyperEVM の Euler を本番と同じ取引で試算する単位は無かった
  （liq_paper_euler は DISABLED で HyperEVM は式だけ、fb_liq_euler_arb_0a1e は Arbitrum）。
- 弱い点：相手の純益は 1 件 2 ドル弱（取り分の 75% を優先料に払っている＝競り）。HyperEVM は live/limits.yaml に無いので、本番にはオーナーのチェーン追加が要る。J への寄与は今は 0。

## 仮説
清算者が 1 者で、取り分（7 ドル）のうち 5 ドルを優先料に払っている。同じ清算を Morpho のフラッシュローンで試算すれば、相手と同じ額（USDC 7 前後）が見え、
相手の Liquidate より前のブロックで見えている回（won_race）がある。

## 作り（fb_liq_euler_arb_0a1e の写し。変えた所）
| 項目 | 写し元（Arbitrum） | この単位（HyperEVM） |
|---|---|---|
| EVC | 0x6302ef0f…1066 | 0xceAA7cdC…3db4（liq_paper_euler の表。vault の EVC() と毎回比べ、違えば market_config_bad で止まる） |
| 貸し手 | Morpho 0x6c247b1f… | Morpho 0x68e37de8…57cd（fb_liq_hyperlend_hyperevm の相手が USDC を借りた貸し手） |
| 換金の取引所 | 工場のアドレスを固定 | 相手のプール 2 つの factory()・fee() を読み、工場の getPool が同じプールを返すときだけ使う（load_venues） |
| 試算のガス上限 | 無し | SIM_GAS 300 万（12-18 の注意どおり） |
| ガスの単価 | eth_gasPrice | eth_gasPrice と 83 gwei（相手が払った単価）の大きい方 |
| L1 の分 | 0.01 ドル | 0 |
| ログの幅 | 10,000 | 1,000（断られたら半分、下限 125）。さかのぼり 130 万ブロック（約 15 日） |
| ルートが無いとき | 6 時間覚える | 覚えない（工場が読めた次の回に探し直す） |
- 契約 EulerFlashLiquidator は写し元と同じ中身（説明の行だけ変えた。埋め込みのバイトコードは同じ）。minProfit は「試算の利益の半分」と「ガス代の 1.5 倍」の大きい方。
- 利益は借りた通貨（USDC・WHYPE）の増分。同じ借り手の同じ機会は 1 回だけ数える。他人の利益は数えない。

## 測定（前 → 後）
- fb_ の単位：28 個 → 29 個。positive_verified：18 → 18（この単位は 0 から）。比べる指標：この単位の positive_verified・race_cum・fail_by_kind。
- テスト：tests/test_fb_liq_euler_hyperevm_f9bb.py（ネットワークなし 12 個。手元の EVM の 10 個は py-evm が無いこの PC では飛ぶ。サーバーでは写し元と同じ条件で動く）。

## 未確認（RPC の依頼 fb-20261218-1600-euler-hyperevm-shape の答え待ち）
- vault の EVC() が 0xceAA7cdC…3db4 か。プール 0xd727866e・0x6c9a33e3 が Uniswap v3 と同じ形か（factory・fee・slot0／globalState）。違う形（Algebra など）なら契約に受け口を足す必要がある。
- 担保の資産 0x5748ae79…5562 の名前・桁。Morpho（HyperEVM）にある USDC の量（1,900 USDC を借りられるか）。相手が清算した借り手（Liquidate のログ）。
- 中継の hyperevm は公開ノード 1 本で、fb_liq_hyperlend_hyperevm は 1,258 回のうち rpc_denied 447 回。この単位も同じ割合で読めない回が出る見込み。

## 結論（次に見る数字）
- shape_verdict が ok・venue_pools_ok に 0x6c9a33e3 が出る → 前提どおり。出なければ答えを見て直す。
- 1 日たって positive_verified 0・lost_race ばかりなら demote（速さで負け）。won_race が出れば、オーナーに HyperEVM を limits.yaml に足す提案を書く。

## 追記（12-18 16:12 JST、builder-pc）：未確認だった前提を RPC の答えで確かめた（fb-20261218-1600-euler-hyperevm-shape、答え 16:00:16 JST、research レーン）
- vault 0xf9bb65e1 と担保 vault 0x23bf20b4 の EVC()（0xa70354a1）＝ **0xceaa7cdc…3db4**（単位の設定と同じ。コードあり・name "Ethereum Vault Connector"）。
- プール 0xd727866e：factory() 0xff7b3e8c00e57ea31477c32a5b52a58eea47b072・token0 WHYPE 0x5555…5555・token1 0x5748ae79…5562・fee 100・tickSpacing 1・**slot0() が返る・globalState() はリバート＝Uniswap v3 と同じ形**。
  プール 0x6c9a33e3：同じ工場・token0 WHYPE・token1 USDC 0xb88339cb…630f・fee 500・tickSpacing 10・slot0() あり。契約の受け口（uniswapV3SwapCallback）のままでよい。
  slot0 の値段：WHYPE 1 = 63.78 USDC、WHYPE 1 = 0.9690 LHYPE（LHYPE 1 = 1.032 WHYPE）。
- 担保の資産 0x5748ae79…5562：symbol **LHYPE**・18 桁。担保 vault の asset() も同じ。
- Morpho（0x68e37de8…57cd）にある量：**USDC 5,118,696.80・WHYPE 413,738.11**（1,900 USDC のフラッシュは借りられる）。Multicall3 0xcA11…CA11 はコードあり。
- 証拠のブロック 54159430（0x33a6846）の Liquidate のログ（topic0 0x8246cc71…3962、indexed 2 つ＝清算者・借り手、data＝担保 vault・返済額・受け取った持分）：
  清算者 0x57685c9d…c393・借り手 **0x934c8b08a12a2c06641de0e5755fcf77ef609db9**・担保 0x23bf20b4…d357・返済 **1,877.134149 USDC**・持分 **27.416789 LHYPE**（受領書の出入りと一致）。
  イベントの形は単位の読み方（address,address,address,uint256,uint256）と同じ。前後 1,400 ブロックにほかの Liquidate は 0 件。
- eth_gasPrice ＝ 0.1 gwei（相手が払った 82.7 gwei は優先料の上乗せ）。
- サーバーの成績（wiki 16:04 JST 版）：6 回・shape_verdict ok・errors 0・借り手 0 人（さかのぼり 54,194,553 まで。下限 52,908,553）。借り手が入ってくるまで機会は 0 のまま。
- 残る未確認：なし（前提は全部一致）。次に見る数字は accounts（借り手の数）と race_cum。
