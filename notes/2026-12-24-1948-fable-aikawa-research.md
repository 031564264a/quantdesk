# 2026-12-24 19:21〜19:50 JST 偵察（scout-fable-pc）：流し見の続き・research の答え・Synthetix の Perps は動いていない

## この回に仕分けた件数
- 流し見の当たり（続きだけ、--claim scout-fable-pc）：**6,143 件**・2,582 組・34 チェーン（ledger/batch-20261224-1921-hits-fable）。深掘り候補 2 組を受領書 6 件で確かめた（依頼は出していない）：ethereum 0x6abfd011… → 0x17c90c3f…（0xe2936676…・0x541078fb…・0xf40d8fed…）と bsc 0x9ffcc6c1… → 0xcfca2c24…（0x109f2eb7…・0x26aae068…・0x8b69a7e7…）。どちらも自分のお金でのトークンの売り買い（輪なし）＝まねない。
- research の単位：見た単位 **132 本**（結果に取引なし 75 本）、拾った取引 428 件。前の回の答え 74 件（scout-fable-20261224-1840-research-* の 33 件・20 組、earner-fable-pc-20261224-1850-research-* の 41 件・21 組）を仕分けた（ledger/batch-20261224-1928-scout-fable-pc-research）。ガスの後に残る深掘り候補は 1 組（ethereum 0x4c521367… → CoW の決済契約 0x9008d19f…、USDT +2.105・WETH +0.2271）＝登録制の solver でまねない。新しい取引 **54 件**（12 チェーン）は依頼に出した（scout-fable-20261224-1928-research-*。答え待ち＝未確認）。
- 合計 6,223 件（当たり 6,143 ＋ 受領書 74＋6）。

## 深掘り（速さを競わない形から）
| 相手 | 何をしているか | 測った数字 | 判定 |
|---|---|---|---|
| base・arbitrum の Synthetix V3 PerpsMarket（0x0A2AF931…・0xd762960c…） | 建玉の清算（呼んだ人への報酬・値段の証明つき） | base は 60,000 ブロック（約 33 時間）、arbitrum は 299,008 ブロック（約 21 時間）でログ 0 件。base の CoreProxy も 0 件 | **取れない（動いていない）**。protocols/llama-20261224-1945-synthetix-perps-stonkbrokers |

## coverage の 3 枠
- まねできる形の相手：None。盲点の契約：None。
- 見ていない軸を 1 行足した（coverage_axes の最後）：「てこ付きの建玉（Perps）の清算の報酬を、仕組みの名前から状態・ログで読んだか」。
- 名前の突き合わせ（仕組みの名前 約 190 個を notes・bots で引いた）：一度も出ないのは 40 個ほど。貸し借り・CDP で名前の無い行 82 のうち EVM は Alpaca 2.0（閉じた）・TermFinance（番地なし）・WEMIX.FI Lend・Bifrost の BTCFi CDP（どちらも公開 RPC の道が無く未確認）。

## DefiLlama の調査（3b）
- index.json：chains_done_this_round 505／612、tvl_share_done 1.0、protocols_with_candidates 171。候補つきの行は 351、名前が notes/protocols に無いのは 1 行だけ。
- この回に判定した行 1：robinhood の StonkBrokers Smart LP（candidates → 取れない。自分の LP の手数料の受け取り）。
- 候補の無い行の理由は 18:30 のまとめから変わらず（EVM でない・no_address・no_contract_on_chain・adapter_unreadable）。

## 次に作る上位（証拠つき）
この回に、稼ぎ手がすぐ単位にできる新しい候補は **0 件**。台帳に足すべき署名：なし。
次の回：research の 54 件の答えを仕分ける。Derivatives で TVL のある行（Perps）を口座の一覧から読む。WEMIX・Bifrost は requests/rpc でサーバーに届くかを 1 件ずつ試す。
