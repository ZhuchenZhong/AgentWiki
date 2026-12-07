import { useEffect, useState } from "react";
import {
  ArrowLeftIcon,
  ClockIcon,
  PencilSquareIcon,
  DocumentTextIcon,
} from "@heroicons/react/24/outline";
import type { Revision, WikiRecord } from "./api";
import { api, kindLabels, formatDate } from "./api";
import { Button, Empty, Status } from "./components";
import { MarkdownContent, MarkdownPreview } from "./MarkdownContent";

export function Records({
  records,
  selected,
  onSelect,
  onEdit,
  onCreate,
}: {
  records: WikiRecord[];
  selected?: WikiRecord;
  onSelect: (id?: string) => void;
  onEdit: (record: WikiRecord) => void;
  onCreate: () => void;
}) {
  const [history, setHistory] = useState<Revision[]>([]);
  const [historyError, setHistoryError] = useState("");
  const [revision, setRevision] = useState<Revision>();
  useEffect(() => {
    let current = true;
    setRevision(undefined);
    setHistory([]);
    setHistoryError("");
    if (selected)
      api<Revision[]>(`entries/${selected.id}/history`)
        .then((data) => {
          if (current) setHistory(data);
        })
        .catch((e) => {
          if (current) setHistoryError(e.message);
        });
    return () => {
      current = false;
    };
  }, [selected?.id, selected?.revision]);
  const displayed = revision?.document || selected;
  return (
    <div className={`records-layout ${selected ? "has-selection" : ""}`}>
      <section className="record-directory" aria-label="条目列表">
        <div className="directory-caption">
          <span>{records.length} 条记录</span>
          <span>按最近添加排列</span>
        </div>
        {records.length === 0 ? (
          <Empty title="这里还没有条目" onCreate={onCreate}>
            新建一条信息，或调整当前搜索和筛选条件。
          </Empty>
        ) : (
          <ul className="record-list">
            {records.map((record) => (
              <li key={record.id}>
                <button
                  className={`record-row ${selected?.id === record.id ? "selected" : ""}`}
                  onClick={() => onSelect(record.id)}
                  aria-pressed={selected?.id === record.id}
                >
                  <span className="row-meta">
                    <span>{kindLabels[record.kind]}</span>
                    <Status state={record.status} />
                  </span>
                  <strong>{record.title}</strong>
                  <span className="row-preview">
                    <MarkdownPreview text={record.body} />
                  </span>
                  <span className="row-footer">
                    <span>{record.scope}</span>
                    <span>v{record.revision}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="record-detail" aria-label="条目详情">
        {!displayed ? (
          <Empty title="选择一条记录">在这里查看内容、来源和每一次修改。</Empty>
        ) : (
          <>
            <header className="detail-top">
              <Button
                className="back-button"
                onClick={() => onSelect(undefined)}
              >
                <ArrowLeftIcon />
                返回列表
              </Button>
              <span className="detail-type">
                <DocumentTextIcon />
                {kindLabels[displayed.kind]}
              </span>
              {selected && (
                <Button onClick={() => onEdit(selected)}>
                  <PencilSquareIcon />
                  编辑
                </Button>
              )}
            </header>
            <article className="reading-sheet">
              <h2>{displayed.title}</h2>
              <div className="detail-meta">
                <Status state={displayed.status} />
                <span>{displayed.scope}</span>
                <span>版本 {displayed.revision}</span>
              </div>
              {revision && (
                <div className="history-notice">
                  正在查看历史版本 {revision.revision}
                  <button onClick={() => setRevision(undefined)}>
                    返回当前版本
                  </button>
                </div>
              )}
              <MarkdownContent className="record-body" text={displayed.body} />
              {displayed.tags.length > 0 && (
                <div className="tags">
                  {displayed.tags.map((tag) => (
                    <span key={tag}>#{tag}</span>
                  ))}
                </div>
              )}
              <section className="provenance">
                <h3>信息来源</h3>
                <MarkdownContent
                  className="record-source"
                  text={displayed.source}
                />
                <small>更新于 {formatDate(displayed.updated_at)}</small>
              </section>
              <section className="revision-section">
                <h3>
                  <ClockIcon />
                  修改记录
                </h3>
                {historyError && <p role="alert">{historyError}</p>}
                <ol>
                  {history.map((item) => (
                    <li key={item.revision}>
                      <button
                        className={
                          revision?.revision === item.revision ? "chosen" : ""
                        }
                        onClick={() => setRevision(item)}
                      >
                        <span>版本 {item.revision}</span>
                        <time dateTime={item.at}>{formatDate(item.at)}</time>
                        <span className="revision-actor">{item.actor}</span>
                      </button>
                    </li>
                  ))}
                </ol>
              </section>
            </article>
          </>
        )}
      </section>
    </div>
  );
}
