export type User = {
  username: string;
  display_name: string;
  role: "manager" | "partner" | string;
};

export type LoginResponse = {
  token: string;
  user: User;
};

export type DashboardResponse = {
  stock_count: number;
  stock_purchase_total: number;
  expense_total: number;
  vehicles: Array<Record<string, unknown>>;
  role: string;
};

const API_BASE_URL = (
  process.env.EXPO_PUBLIC_API_BASE_URL ??
  "https://koklu-motors-cloud.onrender.com"
).replace(/\/$/, "");

async function request<T>(
  path: string,
  token?: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  });

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      payload && typeof payload.detail === "string"
        ? payload.detail
        : `İstek başarısız oldu (HTTP ${response.status}).`;
    throw new Error(message);
  }
  return payload as T;
}

export function login(username: string, password: string) {
  return request<LoginResponse>("/api/login", undefined, {
    method: "POST",
    body: JSON.stringify({ username: username.trim(), password }),
  });
}

export function getMe(token: string) {
  return request<User>("/api/me", token);
}

export function getDashboard(token: string) {
  return request<DashboardResponse>("/api/dashboard", token);
}
