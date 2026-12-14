import path from "path";
import { readFileSync } from "node:fs";

import { defineConfig, loadEnv } from "vite";

import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");

  const apiProxyTarget =
    env.KANASU_API_PROXY_TARGET?.trim() || "http://127.0.0.1:8100";

  return {
    plugins: [react()],
    // Do not serve legacy public/replay exports or copy them into builds.
    publicDir: false,

    resolve: {
      alias: {
        "@": path.resolve(__dirname, "./src"),
      },
    },

    server: {
      host: "127.0.0.1",
      https:
        env.KANASU_TLS_CERT && env.KANASU_TLS_KEY
          ? {
              cert: readFileSync(env.KANASU_TLS_CERT),
              key: readFileSync(env.KANASU_TLS_KEY),
            }
          : undefined,
      fs: {
        deny: [
          ".env",
          ".env.*",
          "**/*.{crt,pem,key,sqlite,sqlite3,db}",
          "**/.git/**",
          "**/public/replay/**",
        ],
      },
      proxy: {
        "/api": {
          target: apiProxyTarget,
          changeOrigin: false,
          xfwd: true,
        },
      },
    },
  };
});
