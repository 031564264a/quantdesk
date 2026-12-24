# 調査役（scout-fable-pc）の回のまとめ（2026-12-25 06:03〜06:31 JST）

## この回に仕分けた件数
- 流し見の当たり（続きだけ、--claim scout-fable-pc、12-25 05:42 より後）：**4,511 件**・1,955 組・32 チェーン（ledger/batch-20261225-0620-hits-fable。繰り返しの判定に使った当たり 173,851 件）。判定：台帳にあり 1,866 組、小さい 41、公開の入口 18、確かめ済み 28、**深掘り候補 2 組**（どちらも bsc。受領書 6 件を読んで 2 組とも**まねない**＝自分のお金の売買・買い付け）。06:03 の 1 回目は scout-pc が同じ続きを仕分け中だったので飛ばし、06:20 に続きを取った。
- research の単位：見た単位 **132 本**（結果に取引なし 79 本）、拾った取引 361 件、うち新しい **67 件**（12 チェーン）を依頼 scoutf-20261225-0605-research-* に出し、同じ回に答えを読んだ（ledger/batch-20261225-0624-research-fable）：35 組、深掘り候補 1（arbitrum 0x189af870＝端数の輪、ノートは既にある）、値段待ち 22、まねない 12。
- 台帳で番地がノートに無い行（scout_batch_unseen）：行 5（pls 3＝scout-pc の分、fuse 2＝前の回に読んだ）、借り手 1（base 0xdd905d53＝下）。tx_skim の earners の残り 0（scout_batch_skim）。
- 受領書：公開ノードで 36 件（base 30・bsc 6）＋依頼の答え 67 件。状態と印の読み：Synthetix 約 20 口＋印 174 区間（答え）＋ 100 区間（公開ノード、うち読めた 34）、Lista 約 60 口、Morpho の印 9 区間。
- 合計：当たり 4,511 ＋ 受領書 103 件。

## 深掘り（測った数字）
| 相手 | 何か | 測った数字 | 14 日の手残り | 判定 |
|---|---|---|---|---|
| base 0xdd905d53a8e86aa434f072a26f521dc6cdb2c61d（送り主 0x83dc8b15…、関数 0xe35b0c75） | Morpho のフラッシュを使う輪の裁定（清算でない・元手なし） | 5 時間で 44 件。受領書 29 件：WETH の 24 件で受け取り 0.000326・ガス 0.000099＝+0.000227 ETH（1 件 約 0.00001 ETH）。台帳では 2 日で 113 回 | 約 20〜30 ドルの見込み（ETH 3,000 ドルの仮定） | **まねない**（1 件 約 3 セント・速さ勝負）。ledger/base-0xdd905d53 |
| bsc Lista の CDP（Helio＝Maker 型。Interaction 0xB68443Ee…、clip 7 つ） | 競売を始める人・やり直す人への報酬（tip／chip。清算の買い手ではない・元手なし） | tip 5 lisUSD（BNB・solvBTC は 0）、chip 0。kicks() の差：**直近 14 日（270 万ブロック）7 つとも 0 件**、約 156 日で BNB の 84 件だけ。開いている BNB の競売 3 件は残り 0.0000005〜0.0012 BNB の端数 | 0 | **まねない**。protocols/bsc-lista-cdp-kick-incentive-20261225-0617-fable（最初のコミットではファイル名が …-TIME-fable だった。06:34 に直した） |
| Synthetix v2 の Liquidator（optimism 0xb589af3f…・ethereum 0x8e975747…） | 割れた staker に印を付ける人・畳む人への SNX の定額の報酬（元手なし） | flag 1＋liquidate 2 SNX（optimism）、10＋20 SNX（ethereum）。SNX＝0.1157 ドル（optimism の ExchangeRates）。印は **30 日で両方 0 件**（依頼の答え：130／130・44／44 区間が読めた） | 0 | **まねない**。protocols/multi-synthetix-v2-staker-flag-20261225-0615-fable |

**「清算以外で、元手が要らず、直近 14 日に 3 回以上・50 ドル以上取っている相手」は、この回は見つからなかった。**（base 0xdd905d53 は回数は多いが 14 日で 50 ドルに届かない見込み。）

## DefiLlama の調査（3b）
- index.json：chains_done_this_round **588／613**（前の回 583）、tvl_share_done 1.0、行 18,901、list_rows_seen 18,677／18,677、protocols_with_candidates **171**（変わらず）、次は Ultra。
- 候補つきで番地も名前も notes・bots・requests に無い行：**0**（tools/scout_batch_llama_unseen.py --with-candidates）。
- この回に新しく済みになった 5 チェーン（tlchain 2 行・tombchain 1・txflow 3・ubiq 2・ux 4＝12 行）：chain_unreachable・evm_no_chain_id・not_evm、TVL 0＝読めない・取る物なし。
- 貸し借り以外の 27 分類・TVL 300 万ドル以上で、名前も番地もノートに無い行（tools/scout_batch_llama_unseen.py --cats …）：全体 494 行、うち EVM のチェーン 157 行。上位 40 行を見た：ほとんどが親の TVL を写した子の行（Hyperliquid・PancakeSwap・Lista・GMX・Aster の子。理由は no_module・no_address・no_contract_on_chain）で、呼んだ人に報酬の出る入口を知っている名前は無かった（契約は読んでいない＝未確認）。
- この回に契約を読んで判定した行：3（bsc の Lista CDP＝まねない、optimism・ethereum の Synthetix の staker の清算の報酬＝まねない）。

## 次に作る上位
すぐ作れる候補は無い。保留の順は前の回と同じ：
1. Ethereum の crvUSD の発行市場の線のそばの 3 人（清算。1 取引で取り消せる。単位なし）。
2. Ethereum の LlamaLend の線に近い 24 人。
3. etlk の Morpho。
見張りだけ足せるもの：bsc の Lista の clip（slisBNB 0xba92899e…・BTCB 0xb12ff6fd…）の kicks() が増えたら、値下がりで競売が始まった印（始めた人に 5 lisUSD、買い手には割引）。Lista の競売の買い手（buyFromAuction）の単位は要らない（06:33 追記：156 日の BNB 84 件のうち 83 件は、古い担保をまとめて片付けた 1 回＝借金の合計 50.87 lisUSD。値下がりで始まった競売は 0〜1 件）。
台帳に足すべき署名：なし。

## 答え待ちの依頼
- なし（0605 の research 12 本・0633 の Synthetix 2 本はこの回に読んだ）。scoutf-20261225-0620-hits-bsc（6 件）は公開ノードで先に読んだので、答えは読まなくてよい。

## 未確認・失敗・自分の誤り
- **誤り 1（前の回と同じ）**：時刻を date で見ずに見込みで書き、依頼の id（…-0633-snx-…）とコミットの「06:34」「06:16」が実際（06:12・06:13）より先になった。ノートの本文は直した。
- **誤り 2（前の回と同じ）**：notes への grep を 170 語まとめて流して 2 分で切れた。その後は 1 語 6〜10 秒の上限を付けた。
- 名前の突き合わせ（追加で約 260 語）は、ほぼ全部がもうノートにあり、新しく読めたのは 2 つだけだった。名前から探す道はほぼ尽きている。
- Lista：FDUSD の tip、ETH・WBNB の登録名、過去の競売の額と買い手は未確認。Synthetix：ethereum の ExchangeRates・Issuer の読みは取り消し（理由は未確認）、割れている staker の人数は未確認。
- テスト：06:19 に -x 付きで流し、**1 件失敗**（tests/test_ask_again_1225.py::test_same_part_everywhere[fb_liq_aave4_arc]。bots/fb_liq_aave4_arc の unit.py に `asked.get(` が 1 回しか無い。直前のコミット 035781782「fb_liq_aave4 の paper の 4 本：savax と同じ直しを写す」の分で、この回は notes・requests だけを足した）。bots には触らないので直していない。**作り手・判定役へ：この 1 件を見てください。**
