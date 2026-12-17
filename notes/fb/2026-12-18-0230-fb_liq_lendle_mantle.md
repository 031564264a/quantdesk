# fb_liq_lendle_mantle（Fable、12-18 02:30 JST、新しい paper の単位＋本番用の契約の写し）

定期の bot 作り。実資金なし・送信なし・鍵なし。live/ai_reviewed.json には載せていない（機械の関門が paper のプラスを確かめてから）。
mantle は本番の損失上限の表の max_gas_gwei に無いので、オーナーが足すまでデプロイも送信も起きない。

## なぜ資金のある 3 チェーンではないか・なぜ 1 つだけか
- 市場の表（wiki status/markets.json、12-18 02:15 JST の版、64 市場）を市場のアドレスで bots/・live/bots/ と突き合わせた。
  Base・Arbitrum・Polygon で証拠の取引がある市場は、どれも既に fb_ の単位か本番がある。残りは 01:30 の回と同じ顔ぶれ
  （comp2_arbitrum_0xf8ec0f、euler_base、euler_polygon の 2 つ）で、証拠の取引が 0 件。作らない。
- 調査ノート（12-18 01:20）の上位 5 は 00:30 から変更なし。1・4 は fb_liq_moonwell_base・fb_moonwell_hold_base・fb_morpho_hold_base、2・3 は fb_liq_trove_eth・fb_liq_hyperlend_hyperevm が既にある。5 は稼ぎ手が未特定。
- u_earner_verify の plausible_evented 9 件のうち、単位が無いのは Mantle の 4 件（0x0cc26940・0x16074648・0x71e0ea4c・0xdf4eeb1d）で、
  どれもこのプール（0xcfa5ae…）の清算者。fb_ の単位が無く、清算の件数が表で最大（355 件/24h）なので、ここを 1 つ作った。
- 見送り：comp2_ethereum_0x6f95d4（+13.37 ドル・清算者 1 人・同じブロック。Ethereum は max_gas_gwei 0）、aave_auto_manta_0x2f9bb7（01:30 の回と同じ理由）、
  aave_auto_soneium_0x3c3987（プラスは 0.05 ドル 1 件・換金が v4）。

## 仮説
Mantle の Aave v2 型のプール 0xCFa5aE7c…7cF3 は 24 時間で清算 355 件・清算者 8 人。プラスの合計は 3.00 ドルしかなく、ほとんどがガス代に届かない塵。
ただし相手の 1 人（0x5d521b4f…）は「隣の Aave v3 型のプールのフラッシュ＋集中流動性 2 段」という、quantdesk に既にある契約（fb_liq_aave2_avax の src 3）と同じ形で
+0.11 ドルを取っている。同じ形を 60 秒おきに試算すれば、塵でない清算がどれだけあるか・先に見える回があるかを数字で出せる。
同じプールを見る cx_mantle_pool_dust（別の相手 0x9208b0db…、集中流動性のプールの flash）は 87 回で機会 0 なので、貸し手を変えた形で比べる。

## まねた相手（数字はサーバーの u_liq_missed。私はこの作業場からチェーンを読めていない＝受領書は未確認）
- 清算者 0x5d521b4fdaf119fecfdf5b89cdff04c471b5fd88（契約 0xed9576a1eac869511184de15fcd2732ac80841f1・関数 0x55f86501、送信者 0x87376d4a…3873）。
  0x26074215b37a8070d85cf53aa54a190cc77be096d7d22adfac5b971ddffd9b9b（ブロック 104686670）：隣のプール 0x458f2934…1422 のフラッシュ → liquidationCall
  （担保 0x09bc4e0d…0df9、借入 0xc96de260…c364 を 4030、借り手 0xa289bfec…deb2）→ プール 0x2b5cb88e…6179 で担保 1.965846 枚 → 0xcda86a27…0bb0
  → プール 0x651c9d1f…a8d5 で借入の資産 4279。+0.1138 ドル、同じブロック。
- 数えるだけ：0x429b6057…2ec9（+2.7303 ドル、フラッシュの記録なし＝元手が要る形）、0x9208b0db…473d（cx の相手）、0xce425230…761a、0x0cc26940…e835。
- 弱い根拠であること：まねた相手自身は plausible_evented に入っていない。同じ表のこの相手のほかの例は −0.05 ドル級で、黒字の例は 1 件（＋隣の市場の +0.0085 ドル）。

## 測定方法
fb_liq_aave_mantle を写した（単位どうしは import しない）。変えたのは 3 点：
1. **貸し手は隣の Aave v3 型のプール（src 3）だけ。** 相手と同じ。契約と埋め込みのバイトコードは fb_liq_aave2_avax と 1 字も違わない（src 3 の分は Opus が未確認のまま）。
   隣のプールは fb_liq_aave_mantle がサーバーで読めている（reserves 10）。
2. 証拠のプールをこの市場の 13 個にし、先頭の 2 つと中継の通貨の先頭を相手の例のものにした（相手の 2 段がそのまま候補に入ることをテストで確かめた）。
3. さかのぼる上限を 60 日にした（v2 型は古い借り手が多い）。ガスが見積もれない回を数えないのは fb_liq_aave_mantle と同じ。

## 弱いところ（正直に）
- **オンチェーンは何も確かめていない。** プールが v2 型だというのも、通貨の名前・桁も私の推定（コードは v2・v3 のどちらの並びでも読み、桁は decimals() を読む）。
- 呼び戻しの名前（uniswapV3SwapCallback だけ受ける）の問題は fb_liq_aave_mantle と同じ。違えば revert_no_data ばかりになる。
- 相手は同じブロックで取る。60 秒おきでは lost_race になりやすい。市場の表でも「遅くても取れた分」は 0。
- 隣のプールのフラッシュは手数料がかかる（Aave v3 の既定 0.05%）。その資産が隣のプールに無ければ借りられない（sim_revert_protocol）。
- 1 日 300 件以上の清算のほとんどは塵。1 回に試算する借り手は 4 人までで、塵は 6 時間飛ばす。借り手が 3,000 人を超えると古い順に落ちる。
- **anvil のテストはこの回は動かしていない**（この作業場に solc・anvil が無く、取りに行く操作は止められた）。契約とバイトコードは既にある写しと同一であることだけをテストで確かめた。

## 前後で比べる指標
- 前の値：このプールで本番と同じ清算の取引を試算できた回は 0（cx_mantle_pool_dust：87 回・opportunities 0・positive 0）。fb_ の positive_verified 0。
- 後で測る：opportunities、positive_verified、fail_by_kind の内訳（dust_skipped / sim_negative / sim_revert_protocol / sim_revert_route / race_lost / price_unreliable）、
  race_cum の won_race ÷（won_race＋lost_race）、venue_factories、evidence_pools_found、earner_seen、candidates の gas_usd。

## テスト
tests/test_fb_liq_lendle_mantle.py：26 本（ネットワークなし 21 本＋ anvil 5 本。この作業場では anvil の 5 本は飛ばされた）。
全体：この作業場（道具なし）で 467 passed・72 skipped → 488 passed・77 skipped。

## 結論
まだ無い（サーバーで動いてから）。3 日で sim_positive_step 0、または dust_skipped・sim_negative・race_lost ばかりなら止める。
