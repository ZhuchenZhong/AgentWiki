import { useEffect, useState } from "react";
import {
  KeyIcon,
  CommandLineIcon,
  ArrowPathIcon,
} from "@heroicons/react/24/outline";
import type { Credential, Connection } from "./api";
import { api } from "./api";
import { Button, CopyCommand, Empty } from "./components";

export function Settings({ page }: { page: "credentials" | "connections" }) {
  const [credentials, setCredentials] = useState<Credential[]>([]);
  const [connections, setConnections] = useState<Connection[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  async function refresh() {
    setLoading(true);
    setError("");
    try {
      if (page === "credentials")
        setCredentials(await api<Credential[]>("credentials"));
      else setConnections(await api<Connection[]>("connections"));
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    void refresh();
  }, [page]);
  return (
    <section className="settings-content">
      <div className="settings-heading">
        <h2>{page === "credentials" ? "凭证引用" : "Agent 接入"}</h2>
        <Button onClick={() => void refresh()} disabled={loading}>
          <ArrowPathIcon />
          刷新
        </Button>
      </div>
      {error && (
        <div className="alert alert-danger" role="alert">
          {error}
        </div>
      )}
      {loading ? (
        <p role="status">正在读取…</p>
      ) : page === "credentials" ? (
        <>
          <p className="settings-intro">
            密钥保存在系统密钥环或你指定的位置。这里仅展示使用入口，普通知识检索不会返回密钥值。
          </p>
          {credentials.length === 0 ? (
            <Empty title="尚未添加凭证">
              在终端中添加凭证，随后可在服务条目里引用它。
            </Empty>
          ) : (
            <div className="reference-list">
              {credentials.map((item) => (
                <article key={item.alias}>
                  <KeyIcon />
                  <div>
                    <h3>{item.alias}</h3>
                    <p>{item.description || "未填写说明"}</p>
                    <code>
                      {item.provider} · {item.locator}
                    </code>
                  </div>
                </article>
              ))}
            </div>
          )}
          <section className="setup-guide">
            <h3>添加与使用</h3>
            <p>
              下面的命令使用当前实例路径；请将 &lt;实例路径&gt;
              换为启动工作台时选择的目录。
            </p>
            <CopyCommand>
              {'agentwiki --instance "<实例路径>" secret set my-service'}
            </CopyCommand>
            <p>
              命令会隐藏输入，并保存到系统密钥环。服务条目中使用{" "}
              <code>secret://my-service</code> 引用。
            </p>
            <p>
              使用 GitHub CLI 等工具的原生登录时，登记它的认证入口，无需导出
              Token。
            </p>
            <CopyCommand>
              {
                'agentwiki --instance "<实例路径>" secret ref github --provider native --locator "gh auth status"'
              }
            </CopyCommand>
          </section>
        </>
      ) : (
        <>
          <p className="settings-intro">
            让 Codex 和 Copilot 通过同一套 Skill
            与命令行读取这个实例。先预览，再安装；切换已有 Wiki 时保留回退入口。
          </p>
          <div className="connection-list">
            {connections.map((item) => (
              <article key={item.client}>
                <div className="connection-logo">
                  <CommandLineIcon />
                </div>
                <div>
                  <h3>
                    {item.client === "codex" ? "Codex" : "GitHub Copilot"}
                  </h3>
                  <p>
                    {item.matches_instance
                      ? "入口已指向当前实例，仍需在 Agent 中验证"
                      : item.managed_instructions
                        ? "已有指引，但尚未确认指向当前实例"
                        : item.skill_exists
                          ? "已有 Skill，需检查是否为旧入口"
                          : "尚未发现 AgentWiki 入口"}
                  </p>
                  <code>{item.home}</code>
                </div>
                <span
                  className={`connection-state ${item.matches_instance ? "ready" : ""}`}
                >
                  {item.matches_instance ? "当前实例" : "需检查"}
                </span>
              </article>
            ))}
          </div>
          <section className="setup-guide">
            <h3>先预览注册内容</h3>
            <CopyCommand>
              {
                'agentwiki --instance "<实例路径>" register plan codex\nagentwiki --instance "<实例路径>" register plan copilot'
              }
            </CopyCommand>
            <p>
              确认预览后，将 <code>plan</code> 换成 <code>apply</code>{" "}
              安装。已有 Wiki 指引或 Skill 会提示冲突，不会直接覆盖。
            </p>
            <h3>接入后的检查</h3>
            <p>
              新建会话，要求 Agent
              查询一条已确认的偏好，再验证一次回写。文件存在只说明入口已安装，不代表每轮都会调用。
            </p>
          </section>
        </>
      )}
    </section>
  );
}
