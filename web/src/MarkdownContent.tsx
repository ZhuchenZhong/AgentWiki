import { memo, useId, useMemo } from "react";
import Markdown from "react-markdown";
import type { Components } from "react-markdown";
import remarkGfm from "remark-gfm";

const plugins = [remarkGfm];
const sharedComponents: Components = {
  img({ src, alt }) {
    // Keep the local workspace's no-remote-images policy without broken image placeholders.
    return src ? (
      <a href={src} target="_blank" rel="noopener noreferrer">
        {alt || "图片"}
      </a>
    ) : (
      <span>{alt || "图片"}</span>
    );
  },
  table({ children }) {
    return (
      <div
        className="markdown-table"
        tabIndex={0}
        role="region"
        aria-label="内容表格"
      >
        <table>{children}</table>
      </div>
    );
  },
};

function componentsFor(prefix: string): Components {
  return {
    ...sharedComponents,
    a({ node: _node, href, children, ...props }) {
      if (!href) return <span>{children}</span>;
      const internal = href.startsWith("#");
      return (
        <a
          {...props}
          href={href}
          aria-describedby={
            props["aria-describedby"] === "footnote-label"
              ? `${prefix}footnote-label`
              : props["aria-describedby"]
          }
          target={internal ? undefined : "_blank"}
          rel={internal ? undefined : "noopener noreferrer"}
        >
          {children}
        </a>
      );
    },
    h2({ node: _node, id, ...props }) {
      return (
        <h2 {...props} id={id === "footnote-label" ? `${prefix}${id}` : id} />
      );
    },
  };
}

export const MarkdownContent = memo(function MarkdownContent({
  text,
  className = "",
}: {
  text: string;
  className?: string;
}) {
  const prefix = `${useId()}-`;
  const components = useMemo(() => componentsFor(prefix), [prefix]);
  return (
    <div className={`markdown-content ${className}`}>
      <Markdown
        remarkPlugins={plugins}
        remarkRehypeOptions={{
          clobberPrefix: prefix,
          footnoteLabel: "注释",
          footnoteBackLabel: "返回正文",
        }}
        components={components}
      >
        {text}
      </Markdown>
    </div>
  );
});

export const MarkdownPreview = memo(function MarkdownPreview({
  text,
}: {
  text: string;
}) {
  return (
    <Markdown
      remarkPlugins={plugins}
      allowedElements={[]}
      unwrapDisallowed
      skipHtml
    >
      {text.slice(0, 400)}
    </Markdown>
  );
});
