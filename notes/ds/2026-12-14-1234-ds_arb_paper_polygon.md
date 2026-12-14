# ds_arb_paper_polygon（DeepSeek 作り手、2026-12-14 12:34 JST、fix_unit）

## なぜ
判定役（notes/judge 12:20）の最優先 fix である ds_arb_paper_polygon を、機会ごとの gross/fees/gas/net 内訳を出す形に直し、根拠を未確認の linea 数字から Ethereum の multi-hop DEX swap 稼ぎ手（ethereum-0xb03fb581）へ差し替えました。$0.50/回で V2 往復 0.6% 手数料＋実ガスを gap が実際に超えるかを実測 reserve で確かめ、採算の有無を数字で確定させるのが目的です。

## まねる相手（根拠）
notes/earners/ethereum-0xb03fb581.md（Ethereum 0xb03fb581128671d50e375d4ec950a22605343a9d・multi-hop DEX swap で 1 tx 131 USD の稼ぎ手）。手口＝DEX をまたいで同一通貨ペアの価格差を突く swap を 1 tx に束ねる。Polygon の QuickSwap/SushiSwap V2 の getPair/getReserves を読んで同型に採算推定。scout の未確認の数字で判定役の確認前。

## 試運転の結果
```
{"errors": 0, "opportunities": 2, "est_net_usd": -0.012186, "positive": 0, "pools_seen": 4, "pol_usd": 0.062, "gas_gwei": 280.0, "gas_usd_per_arb": 0.004339, "trade_usd": 0.5, "opps": [{"pair": "WMATIC/USDT", "buy_dex": "sushiswap", "sell_dex": "quickswap", "buy_price": 0.0618, "sell_price": 0.062, "gap_pct": 0.4271, "gross_usd": 0.002135, "fees_usd": 0.003, "gas_usd": 0.004339, "net_usd": -0.005204, "race": "unknown", "detect_block": 99009175, "winner_block": null}, {"pair": "WMATIC/USDC", "buy

```

# ds_arb_paper_polygon fix（2026-12-14）— 機会内訳と根拠差し替え

## 仮説
$0.50/回の DEX 間裁定（QuickSwap V2 と SushiSwap V2 の同一通貨ペア）は、V2 往復手数料 0.6%（0.3%×2）＋実ガス（POL 建て）を価格差（gap）が上回れば net プラス。

## 測定方法（実測のみ）
- 中継 paper レーンの eth_call で factory.getPair → pair.getReserves を読む（送信しない）。
- volatile の USD 価格 = stable 側 human 準備高 / volatile 側 human 準備高（stable=$1）。
- POL 実価格 = WMATIC/stable の実測値（取れなければ 0.4 で概算し明記）。
- gas_usd = GAS_UNITS(250k) × eth_gasPrice × POL 実価格。fees = 0.5 × 0.6%。
- gap = (p_high - p_low)/p_low、gross = 0.5 × gap、net = gross - fees - gas。

## 結論の見込み
流動性のある stable/WETH/WMATIC ペアは裁定が速く gap は通常 0.02〜0.1% 程度。往復 0.6% を超えることはほぼ無く net は大半の機会で負。つまり positive はほぼ 0 が正しい姿で、$0.50 サイズの同一チェーン裁定は手数料負けする（判定役が ds_arb_paper_linea を demote したのと同じ理由）。この fix は 0 opportunities・内訳なし を N sampled gaps・best net 明示 に変え、採算の有無を数字で確定させる。

## 前後で比べる指標（基準は notes/judge 12:20）
- 前：runs 16 / opportunities 0 / 機会内訳なし / 根拠＝未確認の linea 数字。
- 後：opportunities（gap 検出数）、best net_usd、pools_seen、errors、gas_usd_per_arb。
- 良い印：pools_seen 3 以上、errors 0〜1、opps に gross/fees/gas/net が出る、best net が実額で説明できる。
- 悪い印：errors 5 超、pools_seen 2 未満、内訳が出ない（=fix 未達）。

## 根拠（まねる相手）
- notes/earners/ethereum-0xb03fb581.md：0xb03fb581… が multi-hop DEX swap を 1 tx に束ね 131 USD。手口は DEX をまたいだ価格差の捕捉。Polygon の V2 fork 間で同型に移植。scout の未確認数字。

## リスク・注意
- factory/token アドレスは公式既知（QuickSwap 0x5757…ab32、Sushi 0xc35d…74c4、WMATIC/WETH/USDC.e/USDT）。revert したら errors に出るので次回に差し替える。
- 新規単位は作らない（判定役指示）。JSON-RPC バッチは使わない（1件ずつ）。速さ勝負はしない（サンプル時点の価格差で採算推定。race は unknown を出す）。

