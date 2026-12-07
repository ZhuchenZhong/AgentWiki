export type Kind = "profile" | "preference" | "rule" | "service" | "workflow";
export type State = "active" | "draft" | "archived";
export type RecordInput = {
  kind: Kind;
  title: string;
  body: string;
  scope: string;
  status: State;
  source: string;
  tags: string[];
};
export type WikiRecord = RecordInput & {
  id: string;
  revision: number;
  created_at: string;
  updated_at: string;
};
export type Revision = {
  revision: number;
  actor: string;
  at: string;
  document: WikiRecord;
};
export type Instance = {
  id: string;
  name: string;
  records: number;
  states: Record<State, number>;
  credential_refs: number;
};
export type Runtime = {
  instance_id: string;
  version: string;
};
export type Credential = {
  alias: string;
  provider: string;
  locator: string;
  description: string;
};
export type Connection = {
  client: string;
  home: string;
  skill_exists: boolean;
  managed_instructions: boolean;
  instance: string | null;
  matches_instance: boolean;
};

export const kindLabels: Record<Kind, string> = {
  profile: "个人资料",
  preference: "偏好",
  rule: "规则",
  service: "服务",
  workflow: "工作流",
};
export const stateLabels: Record<State, string> = {
  active: "已确认",
  draft: "待确认",
  archived: "已归档",
};
export async function api<T>(path: string, data?: unknown): Promise<T> {
  const response = await fetch(
    `/api/${path}`,
    data === undefined
      ? { cache: "no-store" }
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        },
  );
  const payload = await response.json();
  if (!response.ok || !payload.ok)
    throw new Error(payload.error || "操作失败，请重试。");
  return payload.data;
}
export const formatDate = (date: string) =>
  new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(date));
