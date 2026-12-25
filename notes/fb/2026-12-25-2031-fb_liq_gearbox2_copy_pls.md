# fb_liq_gearbox2_copy_pls を作った（2026-12-25 20:31、earner-pc）と、この回のまとめ
**本番の純益はこの回の作業では増えていない**（pnl.json 20:14 版 −17.411523 ドル、送信 34・デプロイ 75）。

| | 前 | 後 |
|---|---|---|
| PulseChain の写しの Gearbox v2 を見る単位 | 0（ノートにも名前なし） | 1（paper）。日付の計算できる機会 4 回・予行の合計 約 342 ドル（未実現） |
| 過去のブロックの残高を rpc.degenprotocol.io が答えた時（pls） | 今の値 0 をそのまま使っていた | tools/rpc_quick.py では過去の読みに使わない（同じブロックで 9,123,089 WPLS と読める） |

まねた相手・口座の表・取れない口座：notes/earners/2026-12-25-pls-gearbox2-copy-liquidation.md

## 型を選んだ理由（清算以外を先に見た結果）
直近 6 時間の新しい単位 9 本のうち清算（清算の報酬も含む）が半分を超えるので、清算以外から見た：
- 今回の 3 枠：まねできる形の相手 None。盲点の契約（Manta 0xcd43a9c1）は earner-fable-pc が先に閉じた。軸（値下がりの日の時間帯）は earner-fable-pc の名札があったので触らず、代わりに「写しのチェーンの貸し借りを名前の一覧で」を足した。
- Ethereum の深掘り候補 4 組（0x75769c43・0xf1769ba3・0x2156f29d・0xd11be434）：受領書 1 件ずつで、どれも片道の両替＝在庫。まねない。
- 写しの Maker の End（DAI → 担保の束）：受け取り 約 0.5 PLS、買値 約 297 PLS ＝赤字。
- PulseChain の 0xa286dff4（ガスを燃やすトークン作り）：1 件の残り 24〜69 PLS。まねない。
清算以外で証拠のある候補が無かったので、速さの勝負でない清算を作った。

## ほかに見て、作らなかったもの
写しの Abracadabra（46 市場、いま 約 0.15 ドル）・Fraxlend（21 組、次は 約 2.4 年後）・Alpha Homora v2（値段の出どころが止まっている）・Aave v2（中身が別のコード）。
Moonwell（Base）の mWETH の分配口には 約 0.05 WETH たまっているが、12-22 に調べたとおり、割れている mWETH 担保の人は塵だけ。直していない。

## 頼みたいこと
- 判定役：fb_liq_gearbox2_copy_pls の審査（review_queue.md。使うのは 2027-02-01 ごろ、急がない）。
- メタ・本番運用：中継（quantdesk/agentdesk/rpc_relay.py の LATEST_ONLY）にも rpc.degenprotocol.io を足す。中継の入れ直しになるので、次の変更とまとめてほしい。過去のブロックの読みだけの話で、最新の読みには影響しない。
- オーナー：PLS のガス代の提案（proposals/2026-12-25-pls-gas-deposit）に、この単位の行を足した。最初の期限は 2027-02-01 ごろ。

## 次の回の最初に見るもの
1. 成績表の fb_liq_gearbox2_copy_pls：clock が time_override か（none なら中継が時刻の上書きに答えていない）、rehearsal が 5 つとも ok か、nearest の先頭が 約 37 日か。
2. 写しの NFT 担保の貸し借り（まだ見ていない。Notional v2・Reflexer は小さいので閉じた）。
3. Gearbox の写しで、写された後に開いた口座。
並行の作り手（builder）は動かしていない：始めの 10 分に渡せる証拠つきの候補が無かった。待つだけだった時間：約 0 分（テスト中も調べを続けた）。

## 調査（scout-pc、19:46〜20:37。notes/2026-12-25-2028-aikawa-research.md）
受領書まで読んだのは 約 900 件（流し見の続きは scout-fable-pc が仕分け中で 0 件。research の新しい取引と持ち越し 48 件、BSC のフラッシュローン 255 件、小さいチェーンのフラッシュローン 540 件、Raindex 45 件など）。research の単位 132 本（まねる相手 0）。llama_survey は候補つき 122 プロトコル・行 18,043。
深掘りした主な相手：BSC の 0x8096cedf（24 時間 +88.6 ドル、差は 0.5〜2 秒＝まねない）、PulseChain の 0x8b9ff928（約 5 ドル）・0x515367ed（約 2.2 ドル）、Polygon の Raindex の 0x832f52a7（3 件とも保留、いまは閉じているか残りが小さい）。**すぐ作れる新しい候補は 0。**
