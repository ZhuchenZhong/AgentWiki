import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let vite, MarkdownContent, MarkdownPreview;
before(async () => {
  vite = await createServer({
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
  });
  ({ MarkdownContent, MarkdownPreview } = await vite.ssrLoadModule(
    "/src/MarkdownContent.tsx",
  ));
});
after(async () => {
  await vite?.close();
});

const render = (text) =>
  renderToStaticMarkup(createElement(MarkdownContent, { text }));

test("renders Markdown and GFM while preserving literal code", () => {
  const html = render(`# Heading

**Strong** and ~~old~~ with [a link](https://example.com).

| Item | State |
| --- | --- |
| entry | ready |

- [x] Complete

\`\`\`html
<script>literal example</script>
\`\`\``);
  assert.match(html, /<h1>Heading<\/h1>/);
  assert.match(html, /<strong>Strong<\/strong>/);
  assert.match(html, /<del>old<\/del>/);
  assert.match(html, /<table>/);
  assert.match(html, /<td>ready<\/td>/);
  assert.match(html, /type="checkbox"[^>]*checked/);
  assert.match(html, /href="https:\/\/example.com"/);
  assert.match(html, /rel="noopener noreferrer"/);
  assert.match(
    html,
    /<pre><code[^>]*>&lt;script&gt;literal example&lt;\/script&gt;/,
  );
});

test("does not execute HTML, unsafe links, or load Markdown images", () => {
  const html = render(`<script>alert(1)</script>

<img src="https://example.invalid/tracker" onerror="alert(1)">

[unsafe](javascript:alert(1)) [encoded](java&#x73;cript:alert(1))

![Description](https://example.invalid/image.png)`);
  assert.doesNotMatch(html, /<(script|img)\b/i);
  assert.doesNotMatch(html, /href="javascript:/i);
  assert.match(html, /&lt;script&gt;/);
  assert.match(html, /<span>unsafe<\/span>/);
  assert.match(html, /<span>encoded<\/span>/);
  assert.match(
    html,
    /href="https:\/\/example.invalid\/image.png"[^>]*>Description<\/a>/,
  );
});

test("body and source footnotes point to unique IDs and labels", () => {
  const text = "Note[^same].\n\n[^same]: Explanation.";
  const html = renderToStaticMarkup(
    createElement(
      "article",
      null,
      createElement(MarkdownContent, { text }),
      createElement(MarkdownContent, { text }),
    ),
  );
  const ids = [...html.matchAll(/\bid="([^"]+)"/g)].map((match) => match[1]);
  assert.equal(new Set(ids).size, ids.length);
  const targets = [...html.matchAll(/(?:href="#|aria-describedby=")([^"]+)"/g)];
  assert.ok(targets.length >= 6);
  for (const [, target] of targets)
    assert.ok(ids.includes(decodeURIComponent(target)));
});

test("directory previews contain readable text without nested controls", () => {
  const html = renderToStaticMarkup(
    createElement(MarkdownPreview, {
      text: "# Title\n\n**Important** [link](https://example.com)\n\n- [x] Done",
    }),
  );
  assert.match(html, /Title/);
  assert.match(html, /Important/);
  assert.doesNotMatch(html, /<|\*\*|# Title/);
});
