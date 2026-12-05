'use strict';

const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs/promises');
const path = require('node:path');
const {gzipSync} = require('node:zlib');
const {execFileSync} = require('node:child_process');
const {chromium} = require('playwright');

async function capture(base, directory) {
  // The paper experiment stays hidden on the default compact homepage.
  const address = new URL(base);
  address.searchParams.set('legacySlips','1');
  const captureURL = address.href;
  const browser = await chromium.launch(process.env.COVERAGE_BROWSER_EXECUTABLE
    ? {executablePath:process.env.COVERAGE_BROWSER_EXECUTABLE} : {});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:900}});
    if (process.env.NUKE_PRICE_PREVIEW) {
      assert.equal(address.hostname,'127.0.0.1');
      const html = await fs.readFile(process.env.NUKE_PRICE_PREVIEW,'utf8');
      await page.route(captureURL,route=>route.fulfill({contentType:'text/html; charset=utf-8',body:html}),{times:1});
    }
    await page.goto(captureURL,{waitUntil:'domcontentloaded'});
    for(const selector of ['.dashboard-slip-tools:not([open]) > summary','#paper-experiments:not([open]) > summary']){
      const trigger=page.locator(selector);
      if(await trigger.isVisible())await trigger.click();
    }
    await page.locator('#nuclear-slip').click();
    const button = page.locator('#nuclear-audit-export');
    await button.waitFor({timeout:45000});
    const [download] = await Promise.all([page.waitForEvent('download'),button.click()]);
    const receipt = JSON.parse(await fs.readFile(await download.path(),'utf8'));
    const captured = Date.parse(receipt.captured_at_utc);
    assert.equal(receipt.policy,'NUKE_PAPER_V1');
    assert.equal(receipt.research_only,true);
    assert.equal(receipt.publication_gate,'BLOCKED');
    assert(Number.isFinite(captured) && Math.abs(Date.now()-captured)<120000);
    assert(receipt.decisions.length>0);
    const keys = new Set();
    for (const row of receipt.decisions) {
      const key = JSON.stringify([row.sport,row.event_id,Date.parse(row.start_utc),row.market]);
      assert(row.event_id && row.market && Date.parse(row.start_utc)>captured+300000 && !keys.has(key));
      keys.add(key);
      const ids = new Set(row.outcomes.map(outcome=>outcome.id));
      assert.equal(ids.size,row.outcomes.length);
      assert(row.methods.length>=2);
      if (row.pick === null) assert(row.skip_reason);
      else {
        assert(row.skip_reason === null && ids.has(row.pick));
        const votes = row.methods.filter(method=>method.status!=='NO_USABLE_DIRECTION');
        assert(votes.length>=2 && votes.every(vote=>vote.choice===row.pick));
      }
    }
    const code_revision = execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}).trim();
    const record = {...receipt,code_revision};
    const digest = crypto.createHash('sha256').update(JSON.stringify(record)).digest('hex');
    const archive = path.join(directory,receipt.captured_at_utc.slice(0,10));
    await fs.mkdir(archive,{recursive:true});
    await fs.writeFile(path.join(archive,digest+'.json.gz'),gzipSync(JSON.stringify({...record,sha256:digest})+'\n'),{flag:'wx'});
    console.log(JSON.stringify({captured:receipt.captured_at_utc,selected:receipt.decisions.filter(row=>row.pick!==null).length,
      examined:receipt.decisions.length,digest}));
  } finally {
    await browser.close();
  }
}

capture(process.argv[2] || 'http://127.0.0.1:8177/', process.argv[3] || 'research/nuke-decision-archive')
  .catch(error=>{console.error(error);process.exitCode=1;});
