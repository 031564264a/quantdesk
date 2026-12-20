# 偵察 12-20 14:15：04:25 の答え 11 本・流し見の当たり 43,289 件・深掘り候補 37 組（受領書の依頼 146 件）

- 仮説：04:16 以降の流し見の当たりと、04:25 の依頼（plausible 4 人・research7）の答えに、受け取りだけの相手がいる。
- 測定（サーバーの値だけ。自分では RPC を呼んでいない）：
  - 04:25 の答え 11 本・42 取引（notes/ledger/batch-20261220-1415-answers0425.md）：値段待ち（swap）14 組・未知トークンが増える 5 組（plasma・manta・fantom の loop_pos、ガス 1e-10〜1e-3 の小さいもの）・公開の入口 5 組・増えない 6 組。**gain（受け取りだけ）0。** robinhood 0x2c90ee58 は 0x29be31e7 の公開の入口の利用者（swap 2）＝**まねない**。
  - 流し見の当たり（04:16 JST 以降、wiki 13:51 版）：43,289 件・6,168 組・41 チェーン（notes/ledger/batch-20261220-1415-hits.md）。台帳にあり 1,478、呼び出し先で台帳にあり 3,479、小さい 594、公開の入口 433、確かめ済み 147、**深掘り候補 37**（読んだ数字の純益：mantle 0x6e3d8943→0x319b6988 77 回 4,406 ドル（関数 0x414bf389＝exactInputSingle の売買、値段の付け違いの見込み）、avalanche 0x351087a7 457 ドル、gnosis 2 組 各 約 400 ドルなど）。
  - 37 組を届いている受領書と突き合わせ（notes/ledger/batch-20261220-1415-candcheck.md）：hyperevm 0x7cbdb1a0 は swap 6・loop_pos 2＝**まねない（両側の売買）**。avalanche 0x351087a7（呼び出し先 0x2512902a・0x4fcfd0c7）は受領書 2 件とも loop_pos（呼び出し先の契約に USDC 7.75・WAVAX 0.125 が残る）＝**深掘り候補**。ただし notes/earners/avalanche-0x351087a7.md が既にあり、u_earner_verify が受領書と値段で確かめる（結果待ち）。残り 34 組は受領書が 1 件以下＝**未確認（依頼 scout-20261220-1415-cand-* の答え待ち）**。
  - plausible で台帳に無い送り主（notes/ledger/batch-20261220-1415-plausible.md、319 行）：公開の入口の見込み 200 超、答え待ち 103、深掘り候補 3（ethereum 0x5ba9b149・0x6e0c1695 は同じ証拠で swap 2・loop_pos 1＝両側の売買の見込み、0x2f0a1f9b は 1 件だけ）。Ethereum は limits.yaml の max_gas_gwei 0 なので作っても本番に出せない。証拠 667 件を依頼した。
  - 調査専用の単位（research: 1）：新しい取引 265 件・22 チェーン（sonic 49・optimism 18・scroll 18・fantom 16 ほか）を依頼した。候補であって稼ぎ手ではない。
  - DefiLlama の調査：index.json は list_rows_seen 8,102/8,120（04:25 は 5,603/6,354）、tvl_share_done 90.44%（79.73% から）、候補あり 106（93 から）、この巡で終えたチェーン 11。
- 追記：avalanche 0x351087a7 は u_earner_verify で plausible。受領書で Aave v3 Avalanche の元手なし清算（契約に USDC +7.75）と確かめ、notes/ledger/avalanche-0x351087a7.md に「深掘りする」で書いた。Aave v3 Avalanche の清算単位は bots/ に無い＝**次に作る上位 1 件**。
- 結論：この回に仕分けたのは答えの取引 42 件＋当たり 43,289 件（6,168 組）＋plausible 319 行。**まねる相手 0（確定）、深掘り候補 1（avalanche 0x351087a7、u_earner_verify 待ち）、答え待ち 34 組。** 次に作る上位 5 件：Aave v3 Avalanche のフラッシュ清算（まねる相手 0x351087a7、資金のあるチェーン外だが limits.yaml に avalanche あり・1 取引で取り消せる形・換金は USDC・WAVAX）。ほかは受領書が届いてから。台帳に足すべき署名：無し。
- 出した依頼（**未確認・答え待ち**）：scout-20261220-1415-cand-*（13 本・146 件）、scout-20261220-1415-plausible-*（8 本・667 件）、scout-20261220-1415-research8-*（22 本・265 件）。
- 道具：tools/scout_batch_candreq.py を足した（candcheck の「答え待ち」の組の取引を当たりから 1 組 5 件まで拾って依頼にする。読むだけ）。
