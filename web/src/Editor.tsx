import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { XMarkIcon } from "@heroicons/react/24/outline";
import type { Kind, RecordInput, State, WikiRecord } from "./api";
import { api, kindLabels, stateLabels } from "./api";
import { Button } from "./components";

export function Editor({
  record,
  kind,
  onClose,
  onSaved,
}: {
  record?: WikiRecord;
  kind?: Kind;
  onClose: () => void;
  onSaved: (entry: WikiRecord) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [form, setForm] = useState<RecordInput>(() =>
    record
      ? (Object.fromEntries(
          ["kind", "title", "body", "scope", "status", "source", "tags"].map(
            (key) => [key, record[key as keyof WikiRecord]],
          ),
        ) as RecordInput)
      : {
          kind: kind || "preference",
          title: "",
          body: "",
          scope: "global",
          status: "draft",
          source: "",
          tags: [],
        },
  );
  const [error, setError] = useState("");
  const [tagsText, setTagsText] = useState(() => form.tags.join(", "));
  const initial = useRef(JSON.stringify(form));
  const [announcement, setAnnouncement] = useState("");
  const announcementTimer = useRef<ReturnType<typeof setTimeout> | undefined>(
    undefined,
  );
  const [saving, setSaving] = useState(false);
  const [invalid, setInvalid] = useState<Record<string, boolean>>({});
  useEffect(() => {
    dialog.current?.showModal();
    dialog.current?.querySelector<HTMLInputElement>("#title")?.focus();
    return () => clearTimeout(announcementTimer.current);
  }, []);
  function close() {
    const changed =
      JSON.stringify(form) !== initial.current ||
      tagsText !== form.tags.join(", ");
    if (
      !saving &&
      (!changed || window.confirm("有尚未保存的修改，确定放弃吗？"))
    )
      onClose();
  }
  function field(key: "title" | "body" | "source" | "scope") {
    const message = `请填写${{ title: "标题", body: "内容", source: "信息来源", scope: "适用范围" }[key]}。`;
    return {
      id: key,
      name: key,
      required: true,
      value: form[key],
      "aria-invalid": invalid[key] || false,
      "aria-describedby": invalid[key] ? `${key}-error` : undefined,
      onChange: (
        event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>,
      ) => {
        setForm({ ...form, [key]: event.target.value });
        if (invalid[key])
          setInvalid((old) => ({
            ...old,
            [key]: !event.target.validity.valid,
          }));
        if (event.target.validity.valid) {
          clearTimeout(announcementTimer.current);
          setAnnouncement("");
        }
      },
      onBlur: (
        event: React.FocusEvent<HTMLInputElement | HTMLTextAreaElement>,
      ) => {
        const isInvalid = event.target.matches(":user-invalid");
        setInvalid((old) => ({
          ...old,
          [key]: isInvalid,
        }));
        if (isInvalid && !invalid[key]) {
          clearTimeout(announcementTimer.current);
          setAnnouncement("");
          announcementTimer.current = setTimeout(
            () => setAnnouncement(message),
            500,
          );
        }
      },
      onInvalid: () => {
        clearTimeout(announcementTimer.current);
        setAnnouncement("");
        setInvalid((old) => ({ ...old, [key]: true }));
      },
    };
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const changes = {
        ...form,
        tags: tagsText
          .split(/[,，]/)
          .map((s) => s.trim())
          .filter(Boolean),
      };
      const saved = record
        ? await api<WikiRecord>(`entries/${record.id}`, {
            changes,
            expected_revision: record.revision,
          })
        : await api<WikiRecord>("entries", changes);
      onSaved(saved);
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setSaving(false);
    }
  }
  const title = field("title"),
    body = field("body"),
    source = field("source");
  return (
    <dialog
      ref={dialog}
      className="editor-dialog"
      aria-labelledby="editor-title"
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
    >
      <form onSubmit={submit} aria-labelledby="editor-title">
        <div className="visually-hidden" aria-live="polite">
          {announcement}
        </div>
        <header className="dialog-header">
          <div>
            <h2 id="editor-title">{record ? "编辑条目" : "新建条目"}</h2>
            <p>
              {record
                ? `基于版本 ${record.revision} 修改，保留完整历史。`
                : "保存一条需要跨会话沿用的信息。"}
            </p>
          </div>
          <Button
            className="icon-button"
            aria-label="关闭编辑"
            disabled={saving}
            onClick={close}
          >
            <XMarkIcon />
          </Button>
        </header>
        <div className="dialog-body">
          <label className="form-label" htmlFor="title">
            标题
          </label>
          <input
            className="form-control"
            {...title}
            maxLength={240}
            autoFocus
          />
          <p id="title-error" className="field-error" hidden={!invalid.title}>
            请填写标题。
          </p>
          <div className="form-grid">
            <div>
              <label className="form-label" htmlFor="kind">
                类型
              </label>
              <select
                id="kind"
                name="kind"
                className="form-select"
                value={form.kind}
                onChange={(e) =>
                  setForm({ ...form, kind: e.target.value as Kind })
                }
              >
                {Object.entries(kindLabels).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="form-label" htmlFor="scope">
                适用范围
              </label>
              <small id="scope-hint">
                global 表示通用；特定项目请使用独立范围。
              </small>
              <input
                {...field("scope")}
                className="form-control"
                maxLength={500}
                aria-describedby={
                  invalid.scope ? "scope-hint scope-error" : "scope-hint"
                }
              />
              <p
                id="scope-error"
                className="field-error"
                hidden={!invalid.scope}
              >
                请填写适用范围。
              </p>
            </div>
          </div>
          <label className="form-label" htmlFor="body">
            内容（Markdown）
          </label>
          <textarea
            className="form-control body-editor"
            {...body}
            maxLength={200000}
            rows={9}
          />
          <p id="body-error" className="field-error" hidden={!invalid.body}>
            请填写内容。
          </p>
          <label className="form-label" htmlFor="source">
            来源（Markdown）
          </label>
          <textarea
            className="form-control"
            {...source}
            maxLength={2000}
            rows={3}
            placeholder="例如：用户于 2026-12-03 明确说明"
          />
          <p id="source-error" className="field-error" hidden={!invalid.source}>
            请填写信息来源。
          </p>
          <div className="form-grid">
            <div>
              <label className="form-label" htmlFor="status">
                状态
              </label>
              <select
                id="status"
                name="status"
                className="form-select"
                value={form.status}
                onChange={(e) =>
                  setForm({ ...form, status: e.target.value as State })
                }
              >
                {Object.entries(stateLabels).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="form-label" htmlFor="tags">
                标签（可选，用逗号分隔）
              </label>
              <input
                id="tags"
                name="tags"
                className="form-control"
                value={tagsText}
                onChange={(e) => setTagsText(e.target.value)}
                placeholder="用逗号分隔"
              />
            </div>
          </div>
          <p className="form-hint">
            除标签外均为必填项。只将已确认的信息设为“已确认”。密钥请通过凭证入口保存。
          </p>
          {error && (
            <div className="alert alert-danger" role="alert">
              {error}
            </div>
          )}
        </div>
        <footer className="dialog-footer">
          <Button onClick={close} disabled={saving}>
            取消
          </Button>
          <Button type="submit" primary disabled={saving}>
            {saving ? "保存中…" : "保存条目"}
          </Button>
        </footer>
      </form>
    </dialog>
  );
}
