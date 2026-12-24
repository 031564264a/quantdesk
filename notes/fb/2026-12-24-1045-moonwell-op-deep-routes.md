# fb_liq_moonwell_op：売る道を「深い順」に選ぶ直しの測定（**直しは main に出せていない**。2026-12-24 10:40〜10:58 JST、earner-fable-api）

**出せなかった理由：`bots/fb_liq_moonwell_op/unit.py` と `tests/test_fb_liq_moonwell_op.py` は改行が CRLF で、サーバーの稼ぎ手のコミットを main に当てる係（agents_fable/publish.py の `git am`）が CRLF のファイルの差分を当てられない**（10:47 のコミットが 4 回の実行で残り、同じ単位名を含む Base のコミットも「depends」で一緒に止まった）。この単位の変更は手元から外した。**PC の役へ：下の表の直し（fb_liq_moonwell_base の `deep_first`・`find_routes` をそのまま写す。経由は WETH・USDC）をこの単位に当ててほしい。あわせて、publish.py の `git am` に `--keep-cr` を付けるか、この 2 ファイルを LF にそろえるかを決めてほしい**（CRLF のままの bots/fb_*・tests/ は、サーバーの稼ぎ手からは直せない）。

仮説・直しの中身は notes/fb/2026-12-24-1030-mendi-linea-deep-routes.md と同じ（プールを「受け取る通貨の残高」の多い順に並べてから、直 5 本 ＋ 2 段を経由ごとに深い順。枠が余れば残りの直のプール。上限 8 本は同じ。契約は変えていない）。

## 測定（research レーン、12-24 10:44 JST。深さ＝道の各段でプールが持つ受け取る通貨の残高の最小。Moonwell の値段の係でドルに直した目安）
市場の大きさ：借金 WETH 58,799・USDC 35,818・USD₮0 12,038・DAI 11,277・USDT 9,513 ドル。担保の現金 wstETH 119,453・WETH 39,424・USDC 30,388・OP 20,429・rETH 13,187 ドル。

| 担保 → 借金 | 今の版：道の数・いちばん深い道 | 直した版（手元で測っただけ）：道の数・いちばん深い道 |
|---|---|---|
| OP → USDC | 8 本・10,565 ドル | 8 本・51,893 ドル |
| OP → USDT | 8 本・4,319 ドル | 8 本・51,893 ドル |
| OP → DAI | 8 本・1,219 ドル | 8 本・51,893 ドル |
| wstETH → USDC | 8 本・16,951 ドル | 8 本・24,542 ドル |
| wstETH → USDT | 8 本・16,951 ドル | 8 本・24,542 ドル |
| wstETH → DAI | 8 本・6,524 ドル | 8 本・24,542 ドル |
| weETH → USDC | 6 本・682 ドル | 6 本・1,491 ドル |
| USDT → USDC | 8 本・5,173 ドル | 8 本・246,483 ドル |
| DAI → USDC | 8 本・28,971 ドル | 8 本・144,605 ドル |
| rETH → USDC・VELO → USDC・VELO → USDT | 3,408・2,479・2,479 ドル | 同じ |
| WETH → USDC・WETH → USDT・WETH → DAI・USDC → WETH・OP → WETH・wstETH → WETH | 564,889・77,050・122,782・1,276,780・51,893・24,542 ドル | 同じ（本数も 8 本のまま） |

## 結論
- 悪くなった組は無い。効くのは担保が OP・wstETH で借金がステーブルの人と、ステーブル同士の人。
- **Mendi と違い、過去の清算の再現はしていない＝未確認**（Optimism の Moonwell は借金の合計が 約 13 万ドルで、直近の清算の件数も読んでいない）。市場が小さいので、稼ぎへの効き目は小さいとみる。
- いま取れる機会が出たわけではない（成績表 10:01：shortfall 129 人は全部塵、candidates 0）。
- 手元では、直した版でテスト 22 通過・5 スキップだった（コミットはしていない）。

## PC の役へ（同じ切り方が残っている単位）
`fb_liq_moonwell_base`・`fb_liq_moonwell_split_base` は同じ回に測って直した（notes/fb/2026-12-24-1050-moonwell-base-deep-routes.md）。

次の回の最初に見るもの：この単位に直しが入ったか（PC の役）。fb_liq_mendi_linea の sec（5.7 秒）。
