import { defineConfig, devices } from '@playwright/test'

// Without PAKKA_WEB_URL a production preview of the built site is started (used by CI for the
// mocked-API security suite). The full quote flow needs a real backend and a fake mic WAV.
const external = process.env.PAKKA_WEB_URL

export default defineConfig({
  testDir: './e2e',
  timeout: 180_000,
  expect: { timeout: 60_000 },
  reporter: 'list',
  webServer: external
    ? undefined
    : { command: 'npm run preview -- --port 4173 --strictPort', url: 'http://localhost:4173', reuseExistingServer: true },
  use: {
    baseURL: external ?? 'http://localhost:4173',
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
