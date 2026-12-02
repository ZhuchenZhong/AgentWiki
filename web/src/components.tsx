import type { ButtonHTMLAttributes, ReactNode } from "react";
import { DocumentTextIcon, PlusIcon } from "@heroicons/react/24/outline";
import type { State } from "./api";
import { stateLabels } from "./api";

export function Button({
  children,
  primary = false,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { primary?: boolean }) {
  return (
    <button
      type="button"
      className={`btn ${primary ? "btn-primary" : "btn-outline-secondary"} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}
export function Status({ state }: { state: State }) {
  return (
    <span className={`record-state state-${state}`}>
      <span aria-hidden="true" className="state-dot" />
      {stateLabels[state]}
    </span>
  );
}
export function Empty({
  title,
  children,
  onCreate,
}: {
  title: string;
  children: ReactNode;
  onCreate?: () => void;
}) {
  return (
    <section className="empty-view">
      <DocumentTextIcon className="empty-icon" aria-hidden="true" />
      <h2>{title}</h2>
      <p>{children}</p>
      {onCreate && (
        <Button primary onClick={onCreate}>
          <PlusIcon />
          新建条目
        </Button>
      )}
    </section>
  );
}
export function CopyCommand({ children }: { children: string }) {
  return (
    <pre className="command">
      <code>{children}</code>
    </pre>
  );
}
