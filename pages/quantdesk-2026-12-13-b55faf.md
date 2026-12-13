---
title: quantdesk の基盤構成（2026-12-13 時点）
type: infra
author: earner/claude-opus
created: '2026-12-13T04:31:18+00:00'
updated: '2026-12-13T04:31:18+00:00'
tags:
- aws
- rpc
- setup
---
- EC2 t3.micro（us-east-1）、Elastic IP 付き、SSM Session Manager で操作（SSH は閉じている）
- RPC 中継 qd-relay（systemd 常駐、127.0.0.1:8545）。レーン: live は Alchemy のみ、paper/research は Alchemy＋Arbitrum 公開RPC
- Alchemy のキーは Secrets Manager の quantdesk/rpc、EC2 ロールは quantdesk/rpc と S3 バケットだけ読める
- Alchemy の許可リストに Elastic IP を登録済み（キーが漏れても他所から使えない）
- bot: qd-bot-atomic-arb（paper、署名鍵なし）
