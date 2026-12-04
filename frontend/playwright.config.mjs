import {defineConfig} from '@playwright/test';
export default defineConfig({
  testDir:'./tests/e2e',fullyParallel:false,workers:1,retries:0,
  timeout:90000,expect:{timeout:20000},globalTimeout:8*60*1000,
  reporter:[['list']],
  use:{baseURL:process.env.CI_BASE_URL || 'http://127.0.0.1:5186',browserName:'chromium',reducedMotion:'reduce',
    ...(process.env.CI_CHROME_BIN?{launchOptions:{executablePath:process.env.CI_CHROME_BIN,args:['--disable-gpu']}}:{}),
    trace:'retain-on-failure',screenshot:'only-on-failure'},
});
