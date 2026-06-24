import { createContext, useContext, useState, useEffect, type ReactNode } from "react";
import { authApi } from "../api/auth";

interface User {
  id: number;
  email: string;
  name: string;
  role: "patient" | "doctor" | "admin";
}

interface AuthContextType {
  user: User | null;
  token: string | null;
  login: (email: string, password: string) => Promise<void>;
  register: (data: { email: string; password: string; name: string; role: string }) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("token"));

  useEffect(() => {
    if (token) {
      authApi.me().then(r => setUser(r.data)).catch(() => {
        localStorage.clear();
        setToken(null);
      });
    }
  }, [token]);

  const login = async (email: string, password: string) => {
    const r = await authApi.login(email, password);
    const { access_token, user_id, role, name } = r.data;
    localStorage.setItem("token", access_token);
    setToken(access_token);
    setUser({ id: user_id, email, role, name });
  };

  const register = async (data: { email: string; password: string; name: string; role: string }) => {
    await authApi.register(data);
    await login(data.email, data.password);
  };

  const logout = () => {
    localStorage.clear();
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, token, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be inside AuthProvider");
  return ctx;
}
