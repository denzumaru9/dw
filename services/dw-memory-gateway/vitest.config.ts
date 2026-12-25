import { cloudflareTest, readD1Migrations } from "@cloudflare/vitest-plugin";
import { defineConfig } from "vitest/config";

const migrations = await readD1Migrations(new URL("./migrations", import.meta.url).pathname);

export default defineConfig({
  plugins: [
    cloudflareTest({
      config: true,
      // Keep CI fully offline: no remote Cloudflare proxy or hosted inference is used.
      remoteBindings: false,
      miniflare: {
        bindings: {
          DW_API_ORIGIN: "https://memory-service.example",
          DW_GATEWAY_HMAC_KEY: "test-only-gateway-key-0123456789abcdef",
          INSTALLATION_REGISTRY: JSON.stringify({ installations: [] }),
          TEST_MIGRATIONS: JSON.stringify(migrations),
          DW_MEMORY_ENCRYPTION_KEYS: JSON.stringify({
            "test-v1": "AQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQE=",
          }),
          DW_MEMORY_ENCRYPTION_ACTIVE_KEY_ID: "test-v1",
          DW_TERMINAL_GITHUB_TOKEN: "test-only-github-token",
        },
      },
    }),
  ],
  test: {
    include: ["test/**/*.test.ts"],
    setupFiles: ["./test/apply-migrations.ts"],
    testTimeout: 10_000,
    hookTimeout: 10_000,
  },
});
