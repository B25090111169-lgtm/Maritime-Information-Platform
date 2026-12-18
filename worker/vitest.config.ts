import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    globalSetup: ["./test/global-setup.ts"],
    testTimeout: 20000,
    hookTimeout: 120000,
    fileParallelism: false,
  },
});
