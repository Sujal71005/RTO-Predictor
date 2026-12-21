import React, { createContext, useContext, useEffect, useState } from "react";
import { apiClient, getStoredToken, setStoredToken } from "../services/api";
import type { TokenResponse, UserOut } from "../types/api";

interface AuthContextValue {
  user: UserOut | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    business_name: string;
  }) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const [user, setUser] = useState<UserOut | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setLoading(false);
      return;
    }
    apiClient
      .get<UserOut>("/auth/me")
      .then((res) => setUser(res.data))
      .catch(() => {
        setStoredToken(null);
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const login = async (email: string, password: string) => {
    const res = await apiClient.post<TokenResponse>("/auth/login", {
      email,
      password,
    });
    setStoredToken(res.data.access_token);
    setUser(res.data.user);
  };

  const register = async (payload: {
    email: string;
    password: string;
    full_name: string;
    business_name: string;
  }) => {
    const res = await apiClient.post<TokenResponse>("/auth/register", payload);
    setStoredToken(res.data.access_token);
    setUser(res.data.user);
  };

  const logout = () => {
    setStoredToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
