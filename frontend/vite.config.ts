import { defineConfig, type ProxyOptions } from "vite";
import react from "@vitejs/plugin-react";

// The Django API runs on :8000 and sends no CORS headers, so Vite proxies /api to it.
// The proxy drops WWW-Authenticate from 401 responses so the browser does not open its
// own Basic-auth dialog; the app shows its own sign-in form instead.
const api: ProxyOptions = {
  target: process.env.API_URL ?? "http://127.0.0.1:8000",
  changeOrigin: true,
  configure: (proxy) => {
    proxy.on("proxyRes", (res) => {
      delete res.headers["www-authenticate"];
    });
  },
};

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": api } },
  preview: { port: 4173, proxy: { "/api": api } },
});
