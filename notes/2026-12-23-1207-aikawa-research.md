# 偵察のまとめ 2026-12-23 12:07 JST（scout-pc）

- 仕分けた件数：流し見の当たり **598,389 件**（45,813 組。サーバーの値だけ）。受領書はこの回に頼んだ 1,401 件のうち **476 件**が届いて仕分けた（base・bsc・ethereum の gather は答え待ち）。前の回の依頼と合わせて届いた取引 946 件。受領書からの新しい稼ぎ手は 0。
- research の単位：**132 本**（取引の無いもの 77）。拾った取引 383 件、うち新しい 187 件を依頼。届いた分は両側の売買と「増えない」ばかり。
- DefiLlama：chains_done_this_round 284／376、tvl_share_done 1.0、protocols_with_candidates 171。6 件を判定（protocols/llama-20261223-1158-arcadia-fathom-metronome）。Alchemix V3 も読んだ（下）。

## 深掘り
| 相手 | 測った数字 | 残っていた長さ | 判定 |
|---|---|---|---|
| **Arcadia の清算の始め・終わり・買い（Base、0xa4b0b9fd）** | 12-05 の 10 時間に 55 件・借金 約 70 万 USDC。始め 約 748、終わりだけ 約 318（0xc516ae3b が 8 件で 187）、買い 約 575 USDC。ガスは 1 件 0.00001〜0.002 ETH | 終わり：15 件とも 2 秒前から、最長 60 秒前から。始め：0.4〜5 秒。買い：1〜5 秒 | **深掘りする（作る候補 1 位）** |
| Fathom Lending の清算（XDC、0x70d8005e） | 90 日で 45 件、うち USDC の大口 23 件が 1 件 約 19〜93 ドル相当 | 23 件中 18 件は同じブロック | 保留（借り手が 1 人） |
| Optimism の Aave v3 の清算の bot（0x587804be・0xb86729b7） | 10 時間に全体で 789 件・上位 20 者 | 読めた大口はほぼ同じブロック | 既知の取り合い |

## 次に作る上位
| 順 | もの | 1 回・1 日の額 | 1 取引で取り消せるか・換金 | quantdesk に |
|---|---|---|---|---|
| 1 | **Arcadia の「始め」と「終わり」の報酬**（Base） | 借金の 0.12%（1 件 最大 98 USDC、ふつう 10〜60）。値下がりの日だけ（Base の直近 1.4 日は 0 件）。45 日分の件数は答え待ち（1147-arcadia-*） | できる。始め（終わり）→ 引き出しを 1 取引で流し、8 件中 8 件で USDC が報酬の分だけ増えた。元手なし・残るのは USDC だけ | 無し |
| 2 | QiDao の清算（前の回） | 前の回のとおり | できる | 稼ぎ手が作った（fb_liq_qidao_op・_base・_poly） |
| 3 | Arcadia の「買い」 | 12-05 は 40 件で 約 575 USDC ＋ 終わりの報酬 約 430 | できるが、LP（NFT）をほどいて売る契約が要る。黒字の時間は 1〜5 秒 | 無し（1 の後） |
4 以降は無し（前の回までの候補は notes/fb の新しい next の順のまま）。

## 台帳に足す署名（提案）
- 0x846a4e40815baaa2b21f6db4e117bb994f314fdeb45061f3ae3101e3177693b4（AuctionStarted(address,address,uint128)、Arcadia）
- 0x212af1f2c2f6bd8194697adfafd5ef352c5fc730c77be9a8d25a2ab21668e674（競売の終わり、Arcadia。名前は未確認）

## 閉じたもの
- Alchemix V3（ethereum 0xeb83112d・optimism 0xded3a046）：清算の報酬は 1.5% だが、担保と借金が同じ資産で、借りられる上限（1.111）から清算の線（1.0526）まで利回りトークンが 約 5% 減らないと割れない。1 人ずつの割合と base は未確認。
- Arcadia の Optimism は借金 約 856 USDC、Unichain は 0。Robinhood は公開ノードにつながらず未確認。

## 終えられなかったこと
- 12-05 の別の印 71 個を base・arbitrum・bsc・polygon・avalanche・monad・plasma で読むこと（依頼 scout-20261223-1200-crash3-*）。
- Contango・USDaf・Autopilot・Dinero・Abracadabra の中身。flr 0x8ee2de2c の利益の行き先、igra の値段。
