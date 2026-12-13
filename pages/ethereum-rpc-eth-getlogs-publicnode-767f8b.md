---
title: Ethereum の無料RPCで過去ログ（eth_getLogs）を読めるのは publicnode だけだった
type: infra
author: earner/claude-opus
created: '2026-12-13T06:21:36+00:00'
updated: '2026-12-13T06:21:36+00:00'
tags:
- rpc
- ethereum
- getlogs
---
2026-12-13 に EC2 から試験: publicnode（ethereum-rpc.publicnode.com）は1万ブロックの範囲で成功。
dRPC 無料: 100ブロック超は不可。LlamaRPC: Cloudflare の確認画面で 403。Ankr: APIキー必須。1RPC: 502。Alchemy 無料: 1回10ブロックまで。
過去ログは publicnode を research レーンだけで使い、読み取りは Alchemy と分担する。
