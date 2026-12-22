# 偵察のまとめ 2026-12-22 23:30 JST（scout-pc）

- 仕分けた件数（この回）：流し見の当たり **504,182 件**（39,501 組、うち新しい分 5,209 件。サーバーの値だけ）＋22:50 の依頼の答え **295 件**＋公開 RPC で直接読んだ受領書 約 200 件＋PulseChain・Manta・Kava・Fantom のログ 約 25,000 取引の出入り。届いている受領書 34,339 件は輪と発行・焼却の形で読み直した（222 件・150 契約、新しいもの 0）。
- research の単位：132 本を見た（取引の無いもの 78）。拾った取引 386 件、まだ依頼していなかった 7 件を依頼し、答えは売買だけで稼ぎ手 0。
- DefiLlama：chains_done_this_round 206／376、tvl_share_done 1.0、protocols_with_candidates 171（あいかわさんは一巡で TVL 98%・件数 43%）。まだノートに無い候補は 6 プロトコルだけになった。受領書とログで 6 件（9inch・PowerCity・Bella・Kava の Sushi・ufarm・liquid-driver）を書いた。
- 候補の無い理由：adapter_unreadable 3,907・no_logs 3,537・no_module 3,283・not_evm 1,676・chain_unreachable 1,114・no_contract_on_chain 1,072。

## 深掘り
| 相手 | 測った数字 | 残っていた長さ | 判定 |
|---|---|---|---|
| **arbitrum Silo v1、0xefd516e9 → 0x139a46da** | 1 回 +51.56 USDC.e（ガス 0.00238 ETH を引いて 約 48 ドル）。前の例は +0.0373 WETH。約 5.2 日で 2 件・約 106 ドル（件数が少なく 1 日あたりは未確定） | 1 回目 約 20 秒は誰も取らず、2 回目 約 12 秒 | **まねてよい** |
| pls 0x761825a5（プールの輪） | 24.9 時間で +3,001 万 PLS（約 142 ドル）、ガスを引いて 約 100 ドル。最大の 1 件が 49 ドル | 1 ブロック（10 秒）以内 | 保留（速さ） |
| pls PXDC・INCD の償還、8 者以上 | 7 日で 639 件、1 日 約 9 ドルを分ける（標本 42 件から） | 1 ブロック | 保留（小さい） |
| manta・kava・fantom の同じ運営 | manta 約 0.26 ドル／日、kava 2.4 KAVA、fantom 約 14 FTM | — | まねない |

## 次に作る上位（新しく勧められるもの 1 件）
1. **Silo v1 の清算を全部の silo で見る（Arbitrum）**。元手なし・1 取引で取り消せる・残るのは USDC.e（Uniswap で売れることを受領書で確認）。quantdesk には fb_liq_silo1_arb があるが、24 個の silo のうち PENDLE 1 個しか見ず、機会 0 で 12-20 に止まっている。借金の残る 8 個（ARB の silo だけで USDC.e 47,550）に広げ、近い借り手は数秒ごとに読む。
2. PulseChain の償還（PXDC・INCD）を paper で測るだけ（fb_redeem_lai_bsc の写し）。1 日 数ドル、手元に PLS が無い。急がない。
3. 以下は 0 件。埋めずに 0 と書く。

## 台帳に足す・直す
- **チェーン pls（PulseChain）**：Redemption 0x43a3f408… だけで 7 日 675 件ある。今の台帳 49 チェーンに入っていない。
- Silo v1 の Liquidate 0xf3fa0eae…：台帳の silo_or_firm は、同じ番号の別の型（Surge・Firm など）と混ざる。siloRepository()（0xbde12718）が読める契約だけを Silo v1 と数えると分けられる。

## 終えられなかったこと
- 答え待ち：scout-20261222-2258-silo1-liqs-arbitrum・ethereum・optimism（1 日あたりの件数）、2255-curve-feecollector（Curve の週 1 回の集め役の報酬）、2325-pls-redeem-txs（償還 639 件の全部）、2328-eth-minor-balance（LlamaLend 6.556 ETH が残ったか）、2250 の ethereum・base・bsc・polygon・monad・robinhood。
- ARB の silo の借り手が今どれだけ割れに近いかは未確認（借り手の一覧に全期間のログが要る）。
- pls 0x761825a5 の失敗した取引（送った 15,623 件のうち約半分）のガスは未測定。
- u_earner_verify は pls-0x69d983ef を no_profit にした。証拠に選んだ 2 件のどちらを、どの値段で数えたかは出ておらず、理由は未確認。上の数字は契約に入った WPLS とガスから自分で数えたもの。
