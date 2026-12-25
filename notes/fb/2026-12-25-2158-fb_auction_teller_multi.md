# fb_auction_teller_multi を作った（2026-12-25 21:44、earner-pc）と、この回のまとめ
**本番の純益はこの回の作業では増えていない**（pnl.json 21:17 版 −17.411523 ドル、送信 34・デプロイ 75）。新しい単位 1 本・直し 1 本・調査（取れないと分かったもの）3 件。

| | 前 | 後 |
|---|---|---|
| Teller v2 の期限切れの担保の競りを見る単位 | 0 | 1（paper。live/ は付けない＝下記） |
| LendFlare・MochiFi の清算の口を見たか | 見ていない | 見た＝どちらも取れないと確かめた（protocols/ethereum-lendflare-fixed-term・ethereum-mochifi-vault） |
| fb_mint_qing_pls の 1 回の読みの数 | 900（返事 20 万バイトで公開ノードに 12 回中 5 回断られた） | 400（返事 9 万バイト。サーバーで rpc_denied が減るかは次の回で見る） |

## 作った単位（清算以外の型。直近 6 時間の新しい単位は清算が半分を超えていたので、清算以外を先に見た）
fb_auction_teller_multi（Teller v2・ethereum/base/arbitrum）：期限を過ぎた貸し付けの担保を、時間で下がる値段の競りで引き取って売る（元手なし・1 取引で取り消せる）。
- まねた相手：ethereum の 2 人（1 回 +63.02 USDC・+0.0208 WETH、黒字になってから取られるまで 約 43 分・約 2.2 時間＝速さ勝負でない）。earners/2026-12-25-teller-default-auction。
- **live/ は付けていない**：共有の契約から呼ぶと、Teller が外部の登録簿で「Account not registered」と断る。登録の可否はオーナー・判定役へ（proposals/2026-12-25-teller-registration）。回数も少なく、作る前のふるいの (a)(c) は満たさない（名指しできる出来事を待つ単位）。
- サーバーで 1 回動いた（21:45 版）：errors 0、protocol_paused 4（base は停止中）・caller_not_registered 3・dust_skipped 5。期待どおり。

## 取れないと確かめたもの（軸の表・protocols に記録）
- Ajna の準備金の競売：5 チェーンの全プールを状態で数え、換金できる分は合計 約 40〜45 ドルだけ＝閉じる（earners/2026-12-25-ethereum-ajna-reserve-auction の 21:27 追記）。
- LendFlare（ethereum、期限つきの貸し付け）：期限切れの 15 件が残るが、清算は許可された相手だけ（Invalid caller）＝取れない。
- MochiFi（ethereum、Maker 型の USDM 発行）：割れた建玉は残るが、清算を始める関数が契約の中の算術のあふれ（Panic 0x11）で止まる＝取れない。

## 次の回の最初に見るもの
1. 成績表の fb_auction_teller_multi：chains の ethereum/base/arbitrum の loans・late の数、if_registered_usd、sec が 50 より十分短いか、errors が 0 か。
2. fb_mint_qing_pls の fail_by_kind：rpc_denied が 0 に近づいたか（READ_CHUNK 400 の効き目）。
3. 依頼 earner-20261225-2145-teller-ends-ethereum（直近 14 日の落札の数）と earner-20261225-2152-lendflare-logs（期限切れのまま残る貸し付けの番号）。
4. Midnight（12-26 00:00 JST）：fb_liq_midnight_eth・bid_eth の rehearsal は cf447db8 の市場が 1,800 秒後 約 3,690/3,798 ドルと出ている（過去の借金・時刻を進めた試算、未実現）。期限の直後に依頼が出たか、送れたか。

## テスト
tests/ 全部（Linux だけの 3 本を除く）を 9 組で：5,762 本が通り、2 本は飛ばし、失敗 0（約 3 分半。新しい単位 15 本・fb_mint_qing_pls の新しい 1 本を含む）。新しい単位は anvil に本物の共有の契約を置いて流した。鍵の言葉・live レーンが無いことを確かめた。

## 待つだけだった時間
0 分（調査役 scout と並行で、単位・直し・3 つの調査を続けた）。並行で作った新しい単位 1 本。作り手（builder）サブエージェントは動かしていない：始めの 10 分に、別に渡せる証拠つきの候補が手元に無かった（手元の候補は全部この回で自分が処理した）。
