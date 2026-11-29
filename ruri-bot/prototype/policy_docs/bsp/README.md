# BSP circulars for policy search

No circulars are included in the prototype. RuriBot must never cite regulatory text that was not
taken from the official source, so this folder is empty on purpose.

To add one, save the circular's official text as a Markdown file here with this header, then
restart the server (the search index is built at start-up):

```markdown
---
id: BSP-CIRC-1234          # the circular number, used as the citation prefix (BSP-CIRC-1234-S1.1)
title: Circular No. 1234, Series of 2024 - <official title>
source_kind: bsp_circular
issued: 2024-01-31
synthetic: false
source: https://www.bsp.gov.ph/...   # the page the text was copied from
---

## 1.1 <section heading as in the circular>

<section text copied verbatim>
```

Rules:

- Copy the text exactly from the official page and keep the source URL. Do not summarise or
  paraphrase. A citation must point to words the BSP actually published.
- Number each `##` heading (`## 1.1 ...`). The number becomes the passage ID that loan files and
  audit logs cite, so it must not change once cases cite it.
- Files without the `id:` header (like this README) are not indexed.
