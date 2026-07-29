import { create } from "zustand";
import type { TokenResponse, Permissions } from "../types";
import { loginApi, logoutApi } from "../api/client";
import { api } from "../api/client";

interface AuthState {
  token: string | null;
  userId: number | null;
  username: string | null;
  email: string | null;
  role: "admin" | "user" | null;
  permissions: Permissions | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
  hydrate: () => void;
  refreshToken: () => Promise<void>;
  hasPermission: (module: keyof Permissions) => boolean;
}

function parseStoredUser(): Partial<AuthState> {
  try {
    const raw = localStorage.getItem("user_info");
    if (!raw) return {};
    const d: TokenResponse = JSON.parse(raw);
    return {
      token: d.access_token,
      userId: d.user_id,
      username: d.username,
      email: d.email,
      role: d.role,
      permissions: d.permissions,
    };
  } catch {
    return {};
  }
}

export const useAuthStore = create<AuthState>((set, get) => ({
  token: localStorage.getItem("access_token"),
  userId: null,
  username: null,
  email: null,
  role: null,
  permissions: null,
  loading: false,

  hydrate: () => {
    const parsed = parseStoredUser();
    set(parsed);
  },

  login: async (username, password) => {
    set({ loading: true });
    try {
      const data = await loginApi(username, password);
      set({
        token: data.access_token,
        userId: data.user_id,
        username: data.username,
        email: data.email,
        role: data.role,
        permissions: data.permissions,
        loading: false,
      });
    } catch (e) {
      set({ loading: false });
      throw e;
    }
  },

  logout: () => {
    logoutApi();  // fire-and-forget: revoke token server-side
    localStorage.removeItem("access_token");
    localStorage.removeItem("user_info");
    set({ token: null, userId: null, username: null, email: null, role: null, permissions: null });
  },

  refreshToken: async () => {
    const data = await api.get<TokenResponse>("/token/refresh");
    localStorage.setItem("access_token", data.access_token);
    localStorage.setItem("user_info", JSON.stringify(data));
    set({
      token: data.access_token,
      userId: data.user_id,
      username: data.username,
      email: data.email,
      role: data.role,
      permissions: data.permissions,
    });
  },

  hasPermission: (module) => {
    const { role, permissions } = get();
    if (role === "admin") return true;
    return permissions?.[module] ?? false;
  },
}));
