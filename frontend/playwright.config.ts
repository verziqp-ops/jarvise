import {defineConfig} from '@playwright/test';
export default defineConfig({
 testDir:'./tests',fullyParallel:false,workers:1,
 use:{baseURL:'http://127.0.0.1:4173',viewport:{width:1040,height:820},launchOptions:{executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']}},
 reporter:'list'
});
