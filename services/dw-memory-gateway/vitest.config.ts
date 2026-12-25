import { cloudflareTest, readD1Migrations } from "@cloudflare/vitest-plugin";
import { defineConfig } from "vitest/config";

const migrations = await readD1Migrations(new URL("./migrations", import.meta.url).pathname);

export default defineConfig({
  plugins: [
    cloudflareTest({
      config: true,
      // Keep CI fully offline: Workers AI is mocked in unit tests and must not
      // start a remote Cloudflare proxy or consume the daily free allocation.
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
