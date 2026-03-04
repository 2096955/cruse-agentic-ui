/**
 * Smoke test for CRUSE frontend using Playwright.
 * Run with: npx playwright test smoke-test.mjs --config=playwright.config.mjs
 * Or directly: node smoke-test.mjs
 */

import { chromium } from 'playwright';

const BASE_URL = process.env.BASE_URL || 'http://localhost:3002';
const results = [];

function log(test, pass, detail = '') {
  const status = pass ? 'PASS' : 'FAIL';
  results.push({ test, status, detail });
  console.log(`  [${status}] ${test}${detail ? ' — ' + detail : ''}`);
}

async function run() {
  console.log(`\nCRUSE Smoke Tests — ${BASE_URL}\n`);

  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext();
  const page = await context.newPage();

  // Test 1: Homepage loads
  try {
    const res = await page.goto(BASE_URL, { waitUntil: 'domcontentloaded', timeout: 30000 });
    log('Homepage loads', res.status() === 200, `HTTP ${res.status()}`);
  } catch (e) {
    log('Homepage loads', false, e.message);
  }

  // Test 2: Favicon exists
  try {
    const faviconRes = await page.goto(`${BASE_URL}/favicon.svg`, { timeout: 10000 });
    log('Favicon exists', faviconRes.status() === 200, `HTTP ${faviconRes.status()}`);
    await page.goto(BASE_URL, { waitUntil: 'domcontentloaded', timeout: 30000 });
  } catch (e) {
    log('Favicon exists', false, e.message);
  }

  // Test 3: Page renders without crash (wait for React hydration)
  try {
    await page.waitForTimeout(3000);
    const bodyText = await page.textContent('body');
    const hasContent = bodyText && bodyText.length > 10;
    const hasError = bodyText && (bodyText.includes('Application error') || bodyText.includes('unhandled'));
    log('Page renders without crash', hasContent && !hasError,
      hasError ? 'Found error text' : `Body length: ${bodyText?.length || 0} chars`);
  } catch (e) {
    log('Page renders without crash', false, e.message);
  }

  // Test 4: No console errors during load
  const consoleErrors = [];
  page.on('console', msg => {
    if (msg.type() === 'error') consoleErrors.push(msg.text());
  });
  try {
    await page.reload({ waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.waitForTimeout(5000);
    const criticalErrors = consoleErrors.filter(e =>
      !e.includes('Failed to fetch') && // Backend not running is expected
      !e.includes('WebSocket') &&
      !e.includes('ERR_CONNECTION_REFUSED')
    );
    log('No critical console errors', criticalErrors.length === 0,
      criticalErrors.length > 0 ? criticalErrors[0].substring(0, 100) : `${consoleErrors.length} non-critical errors`);
  } catch (e) {
    log('No critical console errors', false, e.message);
  }

  // Test 5: Sign-in page doesn't crash without Clerk
  try {
    const signInRes = await page.goto(`${BASE_URL}/sign-in`, { waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.waitForTimeout(2000);
    const bodyText = await page.textContent('body');
    const hasConfigMsg = bodyText?.includes('not configured') || bodyText?.includes('Authentication');
    const hasCrash = bodyText?.includes('Application error') || signInRes.status() === 500;
    log('Sign-in page safe without Clerk', !hasCrash,
      hasConfigMsg ? 'Shows config message' : `HTTP ${signInRes.status()}`);
  } catch (e) {
    log('Sign-in page safe without Clerk', false, e.message);
  }

  // Test 6: Editor page loads
  try {
    const editorRes = await page.goto(`${BASE_URL}/editor`, { waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.waitForTimeout(2000);
    const bodyText = await page.textContent('body');
    const hasEditor = bodyText?.includes('HOCON') || bodyText?.includes('Editor') || bodyText?.includes('Agent Network');
    log('Editor page loads', editorRes.status() === 200 && hasEditor, `HTTP ${editorRes.status()}`);
  } catch (e) {
    log('Editor page loads', false, e.message);
  }

  await browser.close();

  // Summary
  const passed = results.filter(r => r.status === 'PASS').length;
  const failed = results.filter(r => r.status === 'FAIL').length;
  console.log(`\n${'='.repeat(40)}`);
  console.log(`Results: ${passed} passed, ${failed} failed out of ${results.length} tests`);
  console.log(`${'='.repeat(40)}\n`);

  process.exit(failed > 0 ? 1 : 0);
}

run().catch(e => {
  console.error('Test runner crashed:', e);
  process.exit(1);
});
