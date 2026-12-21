import { cloudflareTest } from "@cloudflare/vitest-plugin";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [
    cloudflareTest({
      config: true,
      miniflare: {
        bindings: {
          DW_API_ORIGIN: "https://memory-service.example",
          DW_GATEWAY_HMAC_KEY: "test-only-gateway-key-0123456789abcdef",
          INSTALLATION_REGISTRY: JSON.stringify({ installations: [] }),
        },
      },
    }),
  ],
  test: {
    include: ["test/**/*.test.ts"],
    testTimeout: 10_000,
    hookTimeout: 10_000,
  },
});
