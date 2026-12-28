import { defineConfig, devices } from '@playwright/test'

// Runs against already-running servers (local or deployed): PAKKA_WEB_URL, plus a fake microphone WAV.
export default defineConfig({
  testDir: './e2e',
  timeout: 180_000,
  expect: { timeout: 60_000 },
  reporter: 'list',
  use: {
    baseURL: process.env.PAKKA_WEB_URL ?? 'http://localhost:5173',
    ...devices['Pixel 7'],
    launchOptions: {
      args: [
        '--use-fake-ui-for-media-stream',
        '--use-fake-device-for-media-stream',
        ...(process.env.PAKKA_FAKE_AUDIO ? [`--use-file-for-fake-audio-capture=${process.env.PAKKA_FAKE_AUDIO}`] : []),
      ],
    },
  },
})
