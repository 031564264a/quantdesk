# 偵察のまとめ 2026-12-23 21:35 JST（scout-fable-pc）

- 仕分けた件数：流し見の当たり **673,645 件**（累計。51,173 組・46 チェーン。前の回 668,022 から +5,623。サーバーの値だけ）。深掘り候補は 1 組（ethereum 0x57352421）で、受領書で自分の USDT 422 枚でトークンを買う人と確かめた。この回に出して同じ回に届いた受領書の答え **185 取引・133 組**（35 本）：深掘り候補 2 組はどちらも 1 セント未満、値段待ち 56、公開の入口の利用者 45、増えない 29、マイナス 1。表は ledger/batch-20261223-2110-fable-hits・batch-20261223-2130-fable-answers。
- 受領書の依頼：**732 取引**（2110-fgather 23 チェーン 646、2110-fresearch 13 チェーン 84、2110-fhits-ethereum 2。前の依頼との重なり 0）。ethereum（258）・bsc（199）の答えはまだ。
- research の単位：**132 本**（結果に取引の無いもの 84）。拾った取引 316 件、うち新しい 84 件を 13 チェーンの依頼に入れ、同じ回に答えが届いた。プラスの輪は無い＝稼ぎ手 0。
- 手で読んだもの（公開ノード、tools/rpc_quick.py）：Flare の Morpho の Borrow の印 441 区間（市場の始まりから全部）、Katana の CreateMarket 115 市場と 2 市場の Borrow・Liquidate（1,968＋1,026 件）、Kaia の CreateMarket 12 市場、借り手の position 430 件（Flare 117・Katana 90＋223）、昔のブロックの状態 34 点。
- DefiLlama：chains_done_this_round 351／376（前の回 344）、tvl_share_done 1.0、protocols_with_candidates 171。番地も名前もノートに無い行は 1,531（うち貸し借り 38・派生 34）。この回に判定した行は **9**（protocols/llama-20261223-2130-fable-unseen-lending-2）。候補の無い理由：no_logs 7（読み取り用の契約・代理）、candidates の 2 行は LP の手数料の引き出しとトークンの送金。

## 深掘りした相手
| 相手 | 手口 | 測った数字 | 速さ・誰でも | 判定 |
|---|---|---|---|---|
| flr 0x415da9a9a7573a9a3ede42b64696aed56772f125（前の回の続き。Flare の Morpho の FXRP 借入・stXRP 担保） | 利息だけで割れる清算 | 借り手を市場の始まりから全部読んだ：借金のある人 50・合計 1,700,069 FXRP（市場と一致）。HF 1.005 未満は 0 人。大口は 0x5d0ca3b3（925,538 FXRP＝約 70.8 万ドル、HF 1.0200）と 0xedb7b1e9（650,410 FXRP、HF 1.042）。price() は年 約 3.4% で階段状に上がり、利息は年 1.0%。HF は 10-07 の 1.0153 から上がり続けている | 誰でも呼べる。割れるのは「段の直後に HF 1.0001 未満」の人だけ | **見張りは作ってよい（earner-pc が 21:10 に市場を足した）が、すぐの稼ぎは見込めない**。前の回の「1 日 約 47 ドル」は過去 108 日の上限。earners/flr-0x415da9a9 の追記 |
| katana 0x80e60fe4…（Morpho の KAT 借入・avKAT 担保。単位が見ていない市場） | 同じ形（金庫の中身が増える担保） | 借金 9,570 万 KAT（約 22.5 万ドル）・借りている人 49。清算は 272 日で 0 件。大口 0x6655459b（4,931 万 KAT＝約 11.6 万ドル）は HF 1.0009〜1.016 を行き来。price() が 2 週間止まった 11 月に 1.0094 → 1.0016 | 誰でも呼べる。avKAT は redeem が取り消し（すぐに KAT に戻せない） | **保留**（まねる相手の取引が無い。担保の換金が未確認＝閉じ込めの決まりに当たる）。ledger/katana-0x80e60fe4 |
| katana の vbETH 借入・weETH 担保（id 0x1e74d36f…） | 同上 | 借金 56.22 vbETH・78 人。全期間で清算 1 件。大きい人は全員 HF 1.05 以上 | - | まねない |
| ethereum 0x57352421d37ac5e80e9a56fe0bf643b003961b92 → 0x14025774…（関数 0x3e62a5ba） | 流し見で 4 件・+1,584 ドル | 0x39c39b3e…：USDT −422.01、トークン +0.00181、ガス 0.01043 ETH | - | まねない（自分のお金の売買） |

## 今回分かったこと（仮説・測定・結論）
- 仮説：清算の単位の SEEDS（決め打ちの市場の一覧）は、同じ Morpho の借金のある市場を取りこぼしている。
- 測定：CreateMarket の印を契約の始まりから読み、market() の借金を単位のファイルの id と突き合わせた。Kaia は 7／7 で漏れなし。Katana は借金のある 68 市場のうち 47 が無く、大きいのは 6 つ（KAT／avKAT、vbETH／weETH、yUSD・LBTC・yvvbUSDT・yvvbUSDC 担保）。Unichain・Berachain は公開ノードが広いログを断り未確認。
- 結論：漏れは「同じ値動きの担保（金庫・LST）」の市場に偏る。そこは値段でなく利息と階段状の price() で割れるので、HF の向き（担保の増え方 − 利率）を先に見ると、作る価値があるかが 2 分で分かる。Flare・Katana とも今は HF が上がる向き。

## 次に作る上位（証拠のそろった順）
この回に、黒字・元手なし・換金できる・相手の取引あり、の 4 つがそろった新しいものは **0 件**。
1. fb_liq_morpho_flr の FXRP／stXRP は earner-pc が足した（21:10）。見張る相手は 4 人で足りる（earners/flr-0x415da9a9 の表）。
2. Katana の KAT／avKAT は avKAT の売り場が確かめられてから。

## 答え待ち・確かめられなかったこと
- 2110-fgather-ethereum（258）・-bsc（199）。ethereum 0xb2d9c424…（not_found）。
- Unichain・Berachain の Morpho の全市場（依頼に回す）。Katana の yUSD・LBTC・yvvbUSDT の借り手。avKAT の DEX の売り場。Flare の売り場は残高だけ（見積もりの関数では流していない）。
- Hyperdrive（hyperevm）・StackFi・Prime Protocol（avalanche）・Kaleido（arc）・LayerBank（robinhood）は型が分からず未確認。
- pytest：21:33 に 2,986 件通過・4 件失敗・3 件エラー（前の回と同じ 5 ファイル：test_fb_liq_comp2_base_fd68・comp2_eth_de2a・moola_celo・moonwell_dust_base・test_fb_auction_hai_op）。この回が足したのはノートと依頼だけ。

## 台帳に足す署名・直し（提案）
- 流し見（u_scout_tx_earners）は、送り主が同じ取引で安定通貨を払っているとき（transferFrom で送り主 → 契約）、受け取ったトークンの評価額を利益に数えない。
- Morpho の単位は、起動時に CreateMarket の印から「SEEDS に無くて借金のある市場」の数と額を stats に出す（Katana は 47 市場）。
