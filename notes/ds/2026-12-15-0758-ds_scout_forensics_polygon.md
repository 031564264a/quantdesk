# ds_scout_forensics_polygon（DeepSeek 作り手、2026-12-15 07:58 JST、new_scout）

## なぜ
notes/earners の forensics 系の記録は arbitrum・base・bsc・optimism・sonic に偏っていて polygon が抜けている（optimism の ds_scout_forensics_optimism は 0x551c92e9 を 1152 回・推定 62.87 ドル/24h で拾えた）。同じ「送信者のトークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス」の見方を polygon に広げ、繰り返しプラスになっている送信者を notes/earners に渡す。

## まねる相手（根拠）
scout のため earner_evidence の代わりに調べるイベントを記載：polygon の ERC20 Transfer（topic0 0xddf252ad…）と Swap/arb 系 tx の receipt（gasUsed・effectiveGasPrice）。型は既存の ds_scout_forensics_optimism / _base / _bsc / _arbitrum / _sonic（同じ手口の別チェーン展開）。

## 試運転の結果
```
{"errors": 1, "opportunities": 3, "est_net_usd": 23.6387, "positive": 3, "scanned_txs": 28, "events": 3, "window_blocks": 640, "runs": 1, "tokens_priced": 3, "earners": [{"chain": "polygon", "address": "0xd0b6b07dca569355adf2766f7197e410ac6cce2a", "contract": "0xc735a00d4ece5198852680b25454a65b544d7015", "method": "swap/arb \u7cfb tx \u306e\u9001\u4fe1\u8005\u30c8\u30fc\u30af\u30f3\u6b63\u5473\u5897\u6e1b\uff08receipt \u306e Transfer \u00d7 DefiLlama \u5b9f\u4fa1\u683c\uff09\u2212\u9001\u4ed8\u3

```

# ds_scout_forensics_polygon（2026-12-15、新規 scout）

## 仮説
- 「同じ送信者が、同じ呼び出し先・同じ selector で繰り返し正味プラス」なら、それが実際に稼いでいる主体である（あいかわ原則の漏斗：機械的チェック → 記録 → 深掘り）。
- この見方は optimism で 0x551c92e9（1152 回・推定 62.87 ドル/24h、ガス 7.8e-5 ドル）を拾えている。polygon は 2 秒ブロック・ガスが安く、forensics 系 scout がまだ 1 本も無いので、同じ手口を広げる価値がある。

## 測定方法
- 中継 research レーンで polygon の head-6 から 80 ブロックおきに 8 点（計 640 ブロック ≒ 21 分）を標本。
- 各ブロックの先頭 6 tx（優先手数料順なので MEV/arb が多い）から、単純 transfer/approve を除いて最大 28 tx を取り、receipt を読む。
- 送信者のトークン正味増減 = receipt の ERC20 Transfer（from=送信者 をマイナス、to=送信者 をプラス）を DefiLlama 実価格で USD 換算。
- 推定純益 = 正味増減 USD − 送付ネイティブ（POL→WPOL 価格）− gasUsed×effectiveGasPrice×POL 価格。
- 価格が取れないトークンが混ざる tx は数えない（過大評価を避ける）。
- 台帳 state['agg'] に送信者ごとの回数・累計・ガス・呼び出し先・selector・証拠 tx を溜め、上位 10 件を earners として返す。

## 結論の見込み
- 2〜3 実行で「同じ送信者が複数回プラス」の候補が 1〜5 人出る見込み。出なければ標本数（SAMPLE_BLOCKS/PER_BLOCK_TXS）を増やすか、polygon の標本チェーンを変える。
- 候補は u_earner_verify が receipt で検証し、plausible/copyable になれば ds_ の作り手がまねる。

## 前後で比べる指標
- 前：notes/earners の polygon forensics 系の記録 0 件。
- 後：polygon の notes/earners の記録件数、earners に残った送信者数、copyable の人数。
- 単位の数字：earners_count（count_24h >= 2 かつ est_profit_usd_24h > 0）、errors、scanned_txs。
- 悪い印：3 実行連続で earners 0、または errors が 1 実行 8 件以上。

