# fb_arb_cycle_base_8a7c（Fable、12-18 06:30 JST、新しい paper の単位＋本番用の契約の写し）

定期の bot 作り。実資金なし・送信なし・鍵なし。live/ai_reviewed.json には載せていない（機械の関門が paper のプラスを確かめてから）。
同じ回の fb_arb_cycle_arb_479b（notes/fb/2026-12-18-0630-fb_arb_cycle_arb_479b.md）と同じ作りで、相手とチェーンだけが違う（単位どうしは import しない）。

## 仮説
Base の契約 0x8a7c2f017d57ad5249ae9f37dff49e65a2eadb80 は、Morpho のフラッシュローン（手数料なし）で借りてプールを回って同じ通貨に戻す裁定をしている。
同じ輪を 30 秒おきに試算すれば、たまに相手より先にガス後プラスが見える。

## まねた相手
- wiki status/event_ledger.json（12-18 06:05 JST）の flash_borrowers：Morpho の借り手として 24 時間で 787 回（Base の 28 者の 1 位。
  最初と最後の記録の間は約 2.8 時間＝1 時間に約 280 回）。証拠の取引 0xff850923c2b784e9cc696f6b22c30fbc6bdf0eb66282549090f0355df80dc193。
- **弱い根拠であること**：根拠は名簿のこの 1 行だけ。notes/earners にノートは無く、関数・プール・手取り・送信者はどれも未確認
  （この作業場からチェーンも探索ページも読めない）。清算や組み替えの契約である可能性がある。
- だから輪は決め打ちで書かず、単位が受領書から覚える。前提が外れていれば earner_verdict と earner_stats（not_cycle・unsupported_venue）に出る。
- Base の Moonwell ではない（「Base の Moonwell 以外を優先」）。

## 測定方法
fb_arb_cycle_arb_479b と同じ。違いは 5 点：
1. チェーン base、Morpho 0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb（リポジトリのほかの単位と同じアドレス）。
2. 数える通貨は USDC・USDbC（1 ドル）と WETH（ETH の価格）。
3. L1 に載せる分は 0.02 ドル（Base のほかの単位と同じ数字）。
4. さかのぼりは 20,000 ブロック（約 11 時間）。相手は回数が多いので、待ち行列は新しい 300 件まで・1 回に受領書 6 件。
5. Aerodrome の集中流動性（Uniswap v3 と同じ Swap のログ・同じ呼び戻し）は種類 0 で回れる。Aerodrome の旧プール・Uniswap v4 は回れない（その取引は捨てる）。
契約（live/Contract.sol）と埋め込みのバイトコードは fb_arb_cycle_arb_479b と 1 字も違わない。

## 弱いところ
- Base の裁定は Aerodrome の旧プールと Uniswap v4 を通るものが多いはずで、相手の輪の大半が unsupported_venue になるかもしれない。
- 速さ（30 秒おき）は相手に及ばない見込み。lost_race と best_gap_bps が主な収穫になりうる。
- 送信者が分からないので、top_senders に受領書の from を出すだけ。

## 前後で比べる指標
- 前の値：Base でフラッシュローンの借り手をまねる単位 0。ds_arb_paper_base は 3 回で止まり 0 件。
- 後で測る：positive_verified、earner_stats、earner_verdict、best_gap_bps、race_cum、fail_by_kind。

## テスト
tests/test_fb_arb_cycle_base_8a7c.py：20 本（内訳は fb_arb_cycle_arb_479b と同じ。この作業場で 19 本通過・solc の 1 本は飛ばし）。

## 結論
まだ無い（サーバーで動いてから）。earner_verdict が「輪が 1 つも無い」なら止める。3 日で sim_positive_step 0・won_race 0 なら止める。
