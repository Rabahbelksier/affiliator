---
name: Cashback entry messages
description: Keep root reply-keyboard entry behavior separate from inline cashback navigation.
---

Each activation of the Cashback reply-keyboard button creates a new message. Inline buttons inside cashback screens continue editing the message that contains them.

**Why:** the user explicitly wants each root activation to appear in a new chat position; reusing the prior message was incorrect.

**How to apply:** when changing cashback message rendering, force fresh sends only for reply-keyboard entry and preserve edit-in-place behavior for callback-driven screens.
