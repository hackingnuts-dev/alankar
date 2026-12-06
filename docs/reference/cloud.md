---
title: "Reference: The cloud"
order: 21
description: "What programs make in the cloud"
generated: true
---

# The cloud

What programs make in the cloud.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [cleaning](#cleaning).

## cleaning

Deletes everything Alankar made in the cloud (the cloud pillar): its storage (the S3 bucket and every file in it) and its cloud functions. It first shows what it would delete and asks, with the program's own "ask"; only yes deletes anything. Only things Alankar made, tagged created-by=alankar, are ever deleted. "alankar cloud cleanup" does the same from a terminal.

Examples:

```alankar fragment
clean up the cloud
```

Every way to write it (the first is the usual one):

- `clean up the cloud`
