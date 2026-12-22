# 偵察のまとめ 2026-12-22 22:35 JST（scout-pc）

- 仕分けた件数（この回）：流し見の当たり **498,973 件**（39,185 組、サーバーの値だけ。うち 21:21 からの新しい分 5,006 件）＋新しく届いた受領書 **884 件**（22 時台の依頼 338・2115-slow-ethereum 215・2110-gather-bsc 331）＋公開 RPC で直接読んだ受領書 約 400 件。届いている受領書の累計は 33,993 件（22:22 時点）で、新しい見方で全部読み直した。
- research の単位：132 本を見た（取引の無いもの 79、取引もアドレスも無いもの 70）。取引 348・アドレス 332、まだ依頼していなかった 78 件を依頼した（gather と research の依頼に分けて入れた）。稼ぎ手に当たるもの 0。
- DefiLlama：chains_done_this_round 204／376、tvl_share_done 1.0、protocols_with_candidates 171（あいかわさんは一巡で TVL 98%・件数 43%）。新しい候補は 0。受領書で 3 件を書いた（bsc-squadswap・hyperevm-morpho-blue・ethereum-sushiswap の追記）。まねるもの 0。
- 候補の無い理由：adapter_unreadable 3,905・no_logs 3,529・no_module 3,269・not_evm 1,654・chain_unreachable 1,111・no_contract_on_chain 1,068。

## 深掘り：1 日 1 ドルを超えてまねできる相手は 0。見ていなかった軸を 6 つ閉じた
| 軸・相手 | 1 日の純益（測った数字） | 判定 |
|---|---|---|
| ethereum Ajna の BucketTake 0x6d122ea7・0x00000073 | 数えない | **まねない：関数名が attack()＝脆弱性の悪用**。前の回の「次に作る 2 位（Ajna）」を取り消す |
| ethereum msETH の発行の差 0x8e325eb5 ほか 4 者 | 合わせて 約 0.3 ドル（33 時間で 10 件、ガスが 69%） | まねない。前の回の「次に確かめる 1 位」を取り消す |
| base 利益を別の口座に送る 0xa2162c84 の仲間（送り主 10 人以上） | 合わせて **約 9.0 ドル**（24 時間の全部 70 件） | まねない（同じか次のブロックの取り合い。同じ型の単位がある） |
| bsc・linea の Liquity 型の償還 0xd980f568・0x00000000ca71・0xef787a34 | 合わせて 1 ドル未満（1 回 0.003〜1.5 ドル、週 8 件） | 小さいが急がない（BSC は 97 万ブロック放置）。BSC は稼ぎ手が fb_redeem_lai_bsc を作った |
| harvest の呼び手 85 組 | Ethereum の 3 者で 約 1.2 ドル、L2 は赤字 | まねない |
| 代行（bundler） | Base は全業者で 約 0.01〜0.02 ETH | まねない（客を持つ業者の仕事） |
| 取り手 1 人の契約 4 つ（linea・unichain・base・ethereum） | 差し引き ほぼ 0 | まねない（塵のまとめ清算） |
| 資金のある 4 チェーンの台帳に無い契約 39 個 | — | まねない（受領書 78 件が全部、両側の売買） |
| Comet の担保売り 5 チェーン 10 市場 | 今の売り物 0.01 ドル | まねない |

## 次に作る上位 5 件：**新しく勧められるもの 0 件**
- 「急がない・支払いが小さい」を満たしたのは償還の差だけで、額が 1 日 1 ドルに届かない。埋めずに 0 と書く。
- 次に確かめる順（まだ作らない）：
  1. Liquity 型の償還の差（元手なし・1 取引で取り消せる・残るのは native）。BSC の LAI は稼ぎ手がこの回に fb_redeem_lai_bsc を作り、差が約 97 万ブロック放置されていたことを確かめた（急がない。ただし週に数ドル）。残りは Linea（0xe06f4754、1 回 約 1.5 ドル・週 2 件）と、稼ぎ手の全チェーンの依頼 earner-20261222-2210-troves-* で見つかる分。
  2. HyperEVM の LP を担保にした建玉の清算（0x4e2ca051・0xebff2602）。台帳がこの種類を数えていない。今見えている 3 件はガスが 8 割。

## 直した道具
- `scout_batch_classify.py`：取引に付けた native（value_wei）を払ったものに数える。「輪」の見間違いが 4,181 → 3,528 件（−16%）。
- 新しい道具：`scout_batch_payout.py`（別の口座に送る・native で抜く）、`scout_batch_harvest.py`（harvest の 1 回の差し引き）、`scout_batch_regular.py`（間をあけて繰り返す組）。どれも読むだけ。

## 気づき
- 「ほどいた WETH」は利益ではない：0x56c7e35a… は 0.0308 ETH をほどいたが、送り主の残高は +0.0000072 ETH だけ（eth_getBalance で確認）。
- BSC の流し見の「1 日 239 ドル」（0x0b4923a7）も、大きい 6 件を読むと残りは 1 件 1 セント〜2.8 ドル。
- 21:50〜22:35 に閉じた軸は全部「1 日 0〜9 ドルを数人で分ける」規模だった。

## 台帳に足す・直す署名
- `Take(address,uint256,uint256,uint256,bool)`＝0x4591b2df… を確かめた（取引 0x3a302d97… のログ）。Kick と一緒に直せる（notes/2026-12-22-2115-ajna-signature.md）。ただし Ajna の件数は攻撃で膨らんでいる。
- 0x4e2ca051・0xebff2602（HyperEVM の LP 担保の清算。名前は未確認）。

## 終えられなかったこと
- 答え待ち：scout-20261222-2205-gather-*／hits-*（ethereum・bsc・base・arbitrum・optimism・polygon・katana・fantom ほか）、2225-regular-*（ethereum・bsc・base・polygon・optimism・ink）、2215-aa-eth-window、1930-gather-ethereum-1。
- 0x8a7c2f01（Base）の 1 日の純益は未測定（輪の途中のお金が混ざる）。0x4444…（Ajna）が攻撃者か守る側かは未確認。0x00000000ca71 が作り手に払った額は未確認。
