---
name: team
description: エージェントチームを組んで作業させる。
argument-hint: "[作業内容]"
disable-model-invocation: true
---

エージェントチームを組んで作業させる。単発のサブエージェントではなく、`name` を付けて起動し、SendMessage で互いに連絡できるチームメイトにする。

作業内容: $ARGUMENTS

作業内容が空なら、直前まで会話していた作業を対象にする。
