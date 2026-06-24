import api from "./client";

export const authApi = {
  login: (email: string, password: string) =>
    api.post("/auth/login", { email, password }),
  register: (data: {
    email: string;
    password: string;
    name: string;
    role: string;
  }) => api.post("/auth/register", data),
  me: () => api.get("/auth/me"),
};
