# fb_liq_aave_mantle_agni（12-19 23:35 JST、作り手 builder-pc、新しい paper の単位＋本番用の契約。確認済みの一覧には載せていない）

実資金なし・送信なし・鍵なし。変えたのは bots/fb_liq_aave_mantle_agni/・tests/test_fb_liq_aave_mantle_agni.py・この文・RPC の依頼 1 本だけ。

## 仮説
Mantle が本番の表に入った（12-19 23:11、コミット 3887ece5。max_gas_gwei に mantle: 100）。確認済みの一覧にある fb_liq_aave_mantle は次の同期からデプロイの対象になる。
しかしその契約（AaveForkLiquidator）が受ける呼び戻しは uniswapV3SwapCallback だけで、まねた相手が換金に使ったプールは Agni（呼び戻しの名前が agniSwapCallback）なので、
換金つきの清算は必ず取り消しになり、デプロイしても 1 回も送れない。

## 測定（サーバーが中継で取った値。私は RPC を呼んでいない）
RPC の答え `pc-20261219-1330-mantle-live-check`（answered 12-19 13:15:17 JST、research レーン、mantle）：
- 相手（契約 0xb17ac94078cc90b9a0571b43945e2c279d264054、証拠 0x9f04e1fc…2dbb・+3.9882 ドル）のプール 2 つの `factory()`（0xc45a0155）：
  0x8fb12e957edbefd0105857fef675d621c8629a71 → **0x25780dc8fc3cfbd75f33bfdab65e969b603b2035**（token0 0x779ded0c…＝USDT0、token1 WMNT、fee 2500）、
  0x36f66548cda219c6fc037037cee063b9f28b13ef → **同じ 0x25780dc8…**（token0 USDC、token1 USDT0、fee 100）。
- 同じ答えの `eth_getCode`（ルーターの候補 3 つ）を関数番号で調べた（手元で keccak を計算）：

| 契約 | コードの長さ（16 進の字数） | 0x25780dc8…（工場）を埋め込み | 持っている呼び戻し |
|---|---|---|---|
| 0x319B69888b0d11cEC22caA5034e25FfFBDc88421（Agni のルーター） | 19,892 | **あり** | **agniSwapCallback 0x5bee97a3**（uniswapV3SwapCallback 0xfa461e33 は無い） |
| 0x5989FB161568b9F133eDf5Cf6787f5597762797F | 24,310 | なし | fusionXV3SwapCallback 0xae067e0f |
| 0x738fD6d10bCc05c230388B4027CAd37f82fe2AF2 | 48,996 | なし | uniswapV3SwapCallback 0xfa461e33 |

- fb_liq_aave_mantle の成績（wiki 23:02 JST 版）：runs 2,719・機会 0・試算 0 回（unhealthy_accounts 0 が続いている）・evidence_pools_found []・venue_factories []
  ＝ 換金つきの試算は 1 回も走っておらず、呼び戻しが合うかはこれまで数字で確かめられていない。fee 2500 は PancakeSwap v3 系の刻み（Uniswap v3 には無い）。

## 結論
- 相手のプールの工場は、agniSwapCallback で支払いを取りに来るルーターが埋め込んでいる工場と同じ ＝ 相手のプールは Agni。
  uniswapV3SwapCallback しか無い契約（fb_liq_aave_mantle・fb_liq_aavefork_mantle_d9a4・fb_liq_lendle_mantle）は、Agni のプールを通る換金ができない**見込み**。
  プールのコードそのものに 0x5bee97a3 があるかは**未確認**（依頼 `fb-20261219-2335-mantle-agni-callback` の答え待ち：プール 2 つの eth_getCode、
  ルーターの factory()、Mantle の 3 単位のほかの証拠のプール 12 個の factory()）。
- fb_liq_aave_mantle の契約は Opus の確認済みの写し（tests/test_ai_live.py が「fb_liq_aavefork_arb と 1 バイトも違わない」を見張っている）なので触らない。別の単位を作った。

## 作ったもの
- `bots/fb_liq_aave_mantle_agni/`：fb_liq_aave_mantle の写し（同じプール 0x458F2934…1422・同じ相手・同じ証拠）。違いは 4 つだけ：
  1. `live/Contract.sol`：`agniSwapCallback(int256,int256,bytes)` を 1 つ足した。中身は uniswapV3SwapCallback と 1 文字も違わない
     （いま swap を呼んでいるプールからだけ・実行中だけ・求められた量だけ払う。fb_liq_aavefork_bsc_cb06 の pancakeV3SwapCallback と同じ足し方）。
  2. `unit.py` の埋め込み（試算で仮のアドレスに置く実行後コード）：fb_liq_aavefork_bsc_cb06 のものの関数番号 1 つ（0x23a69e75 → 0x5bee97a3）を差し替えた。
     この PC に solc が無いため。振り分けは「0x8da5cb5b より小さい組は EQ を順に試す」形で、差し替えた番号の行き先は uniswapV3SwapCallback と同じ本体（テストで手でたどって確かめた）。
     サーバーでコンパイルしたものとは振り分けの並びが違いうる（動きは同じ）。
  3. 名前・仮の置き場所（DRY_ADDR 0x…fb3a9）。
  4. 成績に `agni_factory_seen`（相手のプールの factory() が 0x25780dc8… か）を足した。
- 本番：**いまはデプロイされない**。機械の関門の静的検査が「agniSwapCallback を owner 以外が呼べる」で止まる（live/ai_live.py の許す呼び戻しの一覧に名前が無い。私は変えない場所）。
  確認済みの一覧にも載せていない。guarantor は atomic_revert、entry は liquidate、宛先・守りは fb_liq_aave_mantle と同じ。

## Opus・オーナーへの提案（私は変えていない）
1. 依頼の答えでプールのコードに 0x5bee97a3 があり 0xfa461e33 が無ければ：`live/ai_live.py` の CALLBACKS に `agniSwapCallback` を足す（足す関数は確認済みの
   uniswapV3SwapCallback と同じ 3 行）。そのうえで、この単位を確認済みの一覧に載せるか、paper のプラスを待つかを決める。
2. そのときは fb_liq_aave_mantle（同じプール・換金できない契約）を止めるか、一覧から外す（デプロイ費用だけかかって送れない。両方が動くと同じ借り手に依頼が 2 本出る）。
3. fb_liq_aavefork_mantle_d9a4（一覧にある。借り手 1 人）も同じ契約の系統。プールの工場は答え待ち。

## 前後で比べる指標
- 前：Mantle の Aave v3 型のプールで、Agni のプールを通る換金を本番と同じ取引で試算できる単位 0（fb_liq_aave_mantle は 2,719 回で試算 0）。
- 後で見る：`fb_liq_aave_mantle_agni` の agni_factory_seen（true のはず）・evidence_pools_found（相手の 2 プール）・candidates の result、
  fail_by_kind（sim_revert_protocol の revert_detail が revert_no_data なら、呼び戻し以外の理由＝ガス上限や override。元の単位と同じ回で比べる）、positive_verified。
- 弱いところ：清算できる借り手がいない間（いまは unhealthy 0・7 日で清算 8 件）は、どちらの単位も試算が走らず差が出ない。相手は数秒後に取るので 60 秒おきでは lost_race になりやすい。
  Mantle の eth_call にガス上限を付けるべきか（ほかのチェーンは 300 万）は未確認のまま（Mantle のガスの数え方が違うので付けていない）。
