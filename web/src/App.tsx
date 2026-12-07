import { useCallback, useEffect, useState } from "react";
import {
  AdjustmentsHorizontalIcon,
  ArrowDownTrayIcon,
  ArrowPathIcon,
  Bars3Icon,
  BookOpenIcon,
  CircleStackIcon,
  Cog6ToothIcon,
  CommandLineIcon,
  DocumentTextIcon,
  KeyIcon,
  MagnifyingGlassIcon,
  MoonIcon,
  PlusIcon,
  PowerIcon,
  ShieldCheckIcon,
  SunIcon,
  UserCircleIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import type { Instance, Kind, Runtime, State, WikiRecord } from "./api";
import { api, kindLabels, stateLabels } from "./api";
import { Button } from "./components";
import { Editor } from "./Editor";
import { Records } from "./Records";
import { Settings } from "./Settings";

const icons = {
  profile: UserCircleIcon,
  preference: AdjustmentsHorizontalIcon,
  rule: ShieldCheckIcon,
  service: CircleStackIcon,
  workflow: BookOpenIcon,
};
type Page = "records" | "credentials" | "connections";
export default function App() {
  const [instance, setInstance] = useState<Instance>();
  const [runtime, setRuntime] = useState<Runtime>();
  const [records, setRecords] = useState<WikiRecord[]>([]);
  const [page, setPage] = useState<Page>("records");
  const [kind, setKind] = useState<Kind>();
  const [state, setState] = useState<State | "all">("active");
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState<string>();
  const [editor, setEditor] = useState<WikiRecord | "new">();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [mobileNav, setMobileNav] = useState(false);
  const [closing, setClosing] = useState(false);
  const [closed, setClosed] = useState(false);
  const [theme, setTheme] = useState(
    () => localStorage.getItem("agentwiki-theme") || "light",
  );
  useEffect(() => {
    document.documentElement.dataset.bsTheme = theme;
    localStorage.setItem("agentwiki-theme", theme);
  }, [theme]);
  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [info, entries, running] = await Promise.all([
        api<Instance>("status"),
        api<WikiRecord[]>("entries?status=all"),
        api<Runtime>("runtime"),
      ]);
      setInstance(info);
      setRecords(entries);
      setRuntime(running);
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    void refresh();
  }, [refresh]);
  function navigate(next: Page, nextKind?: Kind) {
    setPage(next);
    setKind(nextKind);
    setSelectedId(undefined);
    setMobileNav(false);
    setQuery("");
  }
  const visible = records.filter(
    (record) =>
      (!kind || record.kind === kind) &&
      (state === "all" || record.status === state) &&
      query
        .toLocaleLowerCase()
        .split(/\s+/)
        .every((term) =>
          [record.title, record.body, ...record.tags]
            .join("\n")
            .toLocaleLowerCase()
            .includes(term),
        ),
  );
  const selected = visible.find((record) => record.id === selectedId);
  const title =
    page === "credentials"
      ? "凭证"
      : page === "connections"
        ? "Agent 接入"
        : kind
          ? kindLabels[kind]
          : "全部条目";
  async function backup() {
    try {
      const data = await api<unknown>("backup");
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
      );
      const a = document.createElement("a");
      a.href = url;
      a.download = `agentwiki-backup-${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setNotice("已生成备份下载。备份含私人资料，请妥善保存；密钥值不在其中。");
    } catch (problem) {
      setError((problem as Error).message);
    }
  }
  async function closeWorkspace() {
    if (!window.confirm("关闭看板并停止本地服务？已保存的内容会保留。")) return;
    setClosing(true);
    try {
      await api("shutdown", {});
      setClosed(true);
      window.close();
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setClosing(false);
    }
  }
  if (closed)
    return (
      <main className="closed-workspace">
        <BookOpenIcon aria-hidden="true" />
        <h1>看板已关闭</h1>
        <p role="status">
          本地服务已收到关闭请求，已保存的内容不会丢失。可以关闭此标签页。
        </p>
        <p>
          下次在 Codex 中使用 $agentwiki open-dashboard，或在 Copilot 中使用
          /agentwiki open-dashboard 即可。
        </p>
      </main>
    );
  return (
    <div className="workspace">
      <a className="skip-link" href="#main">
        跳到内容
      </a>
      {mobileNav && (
        <button
          className="nav-backdrop"
          aria-label="关闭导航"
          onClick={() => setMobileNav(false)}
        />
      )}
      <aside
        id="wiki-navigation"
        className={`sidebar ${mobileNav ? "open" : ""}`}
        aria-label="主导航"
        onKeyDown={(event) => {
          if (event.key === "Escape") {
            setMobileNav(false);
            document.querySelector<HTMLButtonElement>(".mobile-menu")?.focus();
          }
        }}
      >
        <a
          className="wordmark"
          href="#"
          onClick={(e) => {
            e.preventDefault();
            navigate("records");
          }}
        >
          <BookOpenIcon />
          AgentWiki
        </a>
        <div className="instance-switch">
          <span className="instance-avatar">
            {instance?.name.slice(0, 1) || "W"}
          </span>
          <div>
            <strong>{instance?.name || "正在连接"}</strong>
            <span>本地私人实例</span>
          </div>
          <span className="live-dot" aria-label="本地实例" />
        </div>
        <nav>
          <p className="nav-group-label">知识与约定</p>
          <button
            className={`nav-item ${page === "records" && !kind ? "active" : ""}`}
            onClick={() => navigate("records")}
          >
            <DocumentTextIcon />
            全部条目<span className="nav-count">{records.length}</span>
          </button>
          {Object.entries(kindLabels).map(([key, label]) => {
            const Icon = icons[key as Kind];
            return (
              <button
                key={key}
                className={`nav-item ${page === "records" && kind === key ? "active" : ""}`}
                onClick={() => navigate("records", key as Kind)}
              >
                <Icon />
                {label}
              </button>
            );
          })}
          <p className="nav-group-label manage-label">管理</p>
          <button
            className={`nav-item ${page === "credentials" ? "active" : ""}`}
            onClick={() => navigate("credentials")}
          >
            <KeyIcon />
            凭证
          </button>
          <button
            className={`nav-item ${page === "connections" ? "active" : ""}`}
            onClick={() => navigate("connections")}
          >
            <CommandLineIcon />
            Agent 接入
          </button>
        </nav>
        <footer className="sidebar-footer">
          <button
            className="close-workspace"
            onClick={() => void closeWorkspace()}
            disabled={closing}
          >
            <PowerIcon /> {closing ? "正在关闭…" : "关闭看板"}
          </button>
          <button
            aria-label={theme === "light" ? "切换深色主题" : "切换浅色主题"}
            onClick={() => setTheme(theme === "light" ? "dark" : "light")}
          >
            {theme === "light" ? <MoonIcon /> : <SunIcon />}
          </button>
        </footer>
      </aside>
      <main id="main" className="main-area">
        <div className="topbar">
          <div>
            <button
              className="mobile-menu"
              aria-label="打开导航"
              aria-controls="wiki-navigation"
              aria-expanded={mobileNav}
              onClick={() => setMobileNav(true)}
            >
              <Bars3Icon />
            </button>
            <span>我的 Wiki</span>
            <span className="breadcrumb-slash">/</span>
            <strong>{title}</strong>
          </div>
          <span className="topbar-agents">
            Codex <span>·</span> Copilot
          </span>
        </div>
        <div className="page-content">
          <header className="page-heading">
            <div>
              <h1>{title}</h1>
              <p>
                {page === "records"
                  ? "保存长期有效的信息，让不同会话有据可循。"
                  : page === "credentials"
                    ? "管理服务的认证入口，按需访问。"
                    : "让你使用的 Agent 找到同一个 Wiki。"}
              </p>
            </div>
            <div className="heading-actions">
              <Button onClick={() => void backup()} title="下载私人备份">
                <ArrowDownTrayIcon />
                备份
              </Button>
              {page === "records" && (
                <Button primary onClick={() => setEditor("new")}>
                  <PlusIcon />
                  新建条目
                </Button>
              )}
            </div>
          </header>
          {error && (
            <div className="alert alert-danger" role="alert">
              {error}
              <button
                className="alert-dismiss"
                aria-label="关闭错误"
                onClick={() => setError("")}
              >
                <XMarkIcon />
              </button>
            </div>
          )}
          {notice && (
            <div className="alert alert-success" role="status">
              {notice}
              <button
                className="alert-dismiss"
                aria-label="关闭提示"
                onClick={() => setNotice("")}
              >
                <XMarkIcon />
              </button>
            </div>
          )}
          {page === "records" ? (
            <>
              <search className="toolbar" aria-label="筛选条目">
                <div className="search-field">
                  <MagnifyingGlassIcon />
                  <input
                    type="search"
                    aria-label="搜索条目"
                    placeholder="搜索标题、内容或标签…"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                  />
                  {query && (
                    <button aria-label="清除搜索" onClick={() => setQuery("")}>
                      <XMarkIcon />
                    </button>
                  )}
                </div>
                <Button
                  className="icon-button"
                  aria-label="刷新条目"
                  onClick={() => void refresh()}
                  disabled={loading}
                >
                  <ArrowPathIcon />
                </Button>
              </search>
              <div className="state-filters" aria-label="按状态筛选">
                {(["active", "draft", "archived", "all"] as const).map(
                  (key) => (
                    <button
                      key={key}
                      aria-pressed={state === key}
                      className={state === key ? "active" : ""}
                      onClick={() => {
                        setState(key);
                        setSelectedId(undefined);
                      }}
                    >
                      {key === "all" ? "全部" : stateLabels[key]}
                      <span>
                        {
                          records.filter(
                            (r) =>
                              (!kind || r.kind === kind) &&
                              (key === "all" || r.status === key),
                          ).length
                        }
                      </span>
                    </button>
                  ),
                )}
              </div>
              {loading ? (
                <div className="loading-state" role="status">
                  正在读取实例…
                </div>
              ) : (
                <Records
                  records={visible}
                  selected={selected}
                  onSelect={setSelectedId}
                  onEdit={setEditor}
                  onCreate={() => setEditor("new")}
                />
              )}
            </>
          ) : (
            <Settings page={page} />
          )}
        </div>
        <footer className="main-footer">
          <span>AgentWiki{runtime?.version ? ` ${runtime.version}` : ""}</span>
          <span>资料由你管理，Agent 按需读取。</span>
          <Cog6ToothIcon aria-hidden="true" />
        </footer>
      </main>
      {editor && (
        <Editor
          record={editor === "new" ? undefined : editor}
          kind={kind}
          onClose={() => setEditor(undefined)}
          onSaved={(entry) => {
            setEditor(undefined);
            setState(entry.status);
            setKind(undefined);
            setQuery("");
            setSelectedId(entry.id);
            setNotice(`已保存「${entry.title}」，版本 ${entry.revision}。`);
            void refresh();
          }}
        />
      )}
    </div>
  );
}
