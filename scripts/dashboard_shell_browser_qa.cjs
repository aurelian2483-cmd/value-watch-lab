'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const http = require('node:http');
const path = require('node:path');
const { chromium } = require('playwright');

const root = path.resolve(__dirname, '..');
const out = path.join(root, 'work/browser-qa/unified-dashboard');
const mime = { '.html': 'text/html', '.css': 'text/css', '.js': 'application/javascript', '.json': 'application/json' };
const server = http.createServer(async (req, res) => {
  try {
    const name = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
    const file = path.resolve(root, '.' + name + (name.endsWith('/') ? 'index.html' : ''));
    if (!file.startsWith(root + path.sep)) return res.writeHead(403).end();
    const body = await fs.readFile(file);
    res.writeHead(200, { 'Content-Type': mime[path.extname(file)] || 'application/octet-stream' }).end(body);
  } catch {
    if (!res.headersSent) res.writeHead(404);
    res.end();
  }
});

async function main() {
  await fs.mkdir(out, { recursive: true });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const base = 'http://127.0.0.1:' + server.address().port;
  const browser = await chromium.launch();
  const routes = new Set();
  const sizes = [[1440, 1000], [1180, 820], [820, 1180], [390, 844]];
  try {
    for (const [width, height] of sizes) {
      const page = await browser.newPage({ viewport: {width,height}, hasTouch: width < 1440 });
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.addInitScript(() => {
        Object.defineProperty(navigator, 'clipboard', { configurable: true, value: {
          writeText: async value => {
            if (window.denyCopy) throw new Error('Simulated clipboard denial');
            window.copiedLink = value;
          }
        } });
      });
      await page.goto(base + '/?sport=football');
      await page.locator('#events .desk-market-row').first().waitFor();
      assert.equal(await page.locator('#slip-panel').isVisible(),false,'Default homepage does not show the legacy paper panel');
      assert.equal(await page.locator('.mobile-slip-bar').isVisible(),false,'Default homepage does not show the mobile slip drawer button');
      const gold = page.locator('#main-content #weekly-wildcard');
      assert.equal(await gold.count(),1,'Original Gold section has one accessible home');
      assert.equal(await gold.isVisible(),true,'Gold must remain visible independently of the slip panel');
      assert.equal(await gold.getByRole('link',{name:'Open Gold Council',exact:true}).isVisible(),true);
      assert.match(await gold.locator('#wildcard-result').innerText(),/Current seven-day review/);
      const goldSports = await gold.locator('.wildcard-shortlist-top strong').allTextContents();
      assert.equal(goldSports.length,4);
      assert(!goldSports.some(text => /darts|rugby|golf|basketball|cricket/i.test(text)));
      assert.equal(await page.locator('#slip-panel #weekly-wildcard').count(),0);
      await page.locator('#research-pages summary').click();
      assert.equal(await page.getByRole('link',{name:'Daily Paper P/L',exact:true}).isVisible(),true,'Daily P/L remains a separate destination');
      assert.equal(await page.getByRole('link',{name:'Standalone paper desk',exact:true}).isVisible(),true,'Archived paper controls remain reachable');
      await page.goto(base + '/?sport=football&legacySlips=1');
      const first = page.locator('#events .desk-market-row').first();
      await first.waitFor();
      const watch = page.locator('#dashboard-watch');
      assert.equal(await watch.isVisible(), false);
      assert.equal(await page.locator('#copy-event-link').isDisabled(), true);
      assert.equal(await page.locator('#copy-event-link').isVisible(), false);
      assert.equal(await page.locator('#paper-experiments').evaluate(node=>node.open),false);
      if(width===390){
        for(const w of [320,390]){
          await page.setViewportSize({width:w,height});
          const brand=await page.locator('.header-main > .brand').boundingBox();
          const actions=await page.locator('.dashboard-actions').boundingBox();
          assert(brand.x+brand.width <= actions.x+1,'Header must not overlap at '+w+'px');
          assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        }
        const menu=page.locator('#research-pages > summary');
        await menu.click();
        await page.locator('#research-pages [data-view=results]').click();
        await page.locator('#independent-result-summary').getByText(/published prediction records/).waitFor();
        assert.match(await page.locator('#independent-result-summary').innerText(),/matched forecasts/);
        await menu.click();
        await page.locator('#research-pages [data-view=events]').click();
      }
      const sportsRail = page.locator('#dashboard-sports #sport-nav');
      assert.deepEqual(await sportsRail.locator('button[data-sport]').evaluateAll(buttons => buttons.map(button => button.dataset.sport)),['all','football','racing','tennis','nfl']);
      assert.equal(await sportsRail.evaluate(rail => getComputedStyle(rail).flexDirection), 'row');
      assert.equal(await page.locator('#slip-panel').isVisible(), width > 1020);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      // The persistent multi-select tile panel intentionally occupies more
      // vertical space than the old dropdown; verify the first fixture stays
      // accessible by scrolling, rather than requiring it above the fold.
      await first.scrollIntoViewIfNeeded();
      assert.equal(await first.evaluate(node => {
        const rect=node.getBoundingClientRect();
        const x=rect.left + Math.min(rect.width/2, 50);
        const y=Math.max(0,Math.min(innerHeight-1,rect.top+Math.min(20,rect.height/2)));
        return rect.width>0 && rect.height>0 && rect.top < innerHeight &&
          rect.bottom>0 && (node.contains(document.elementFromPoint(x,y)) ||
          node===document.elementFromPoint(x,y));
      }),true,'First fixture accessible after scrolling, not covered by slip dock');
      assert.equal(await page.locator('#page-status').isVisible(), false);
      if (width < 1021) {
        await page.locator('#paper-open').tap();
        await page.locator('#slip-tabs').waitFor();
        await page.keyboard.press('Escape');
        assert.equal(await page.locator('#paper-open').getAttribute('aria-expanded'), 'false');
      }
      await page.screenshot({path: path.join(out, 'dashboard-' + width + '.png')});
      const engine = page.locator('#engine-methods');
      const tile = id => engine.locator('button[data-method="' + id + '"]');
      const lanes = page.locator('[data-bottleneck-lane]');
      const activate = async (sport, expected) => {
        const tab = sportsRail.locator(`button[data-sport="${sport}"]`);
        if (await tab.count()) await tab.click();
        else await page.goto(base + '/?sport=' + sport); // Preserve coverage of explicitly visited archive lanes.
        if (width <= 680) await page.locator('.dashboard-slip-tools:not([open]) > summary').click();
        const disclosure = page.locator('#engine-details:not([open]) > summary');
        if (await disclosure.count()) await disclosure.click();
        if (await tile('current').getAttribute('aria-pressed') === 'true') await tile('current').click();
        if (await tile('bottleneck').getAttribute('aria-pressed') !== 'true') await tile('bottleneck').click();
        const readiness = page.locator('#engine-analysis details').filter({has:lanes.first()}).first();
        await readiness.waitFor();
        if (!(await readiness.evaluate(node => node.open))) await readiness.locator(':scope > summary').click();
        await lanes.first().waitFor();
        assert.deepEqual(await lanes.evaluateAll(nodes => nodes.map(node => node.dataset.bottleneckLane)), expected);
        assert.equal(await lanes.getByText(/Second star withheld/).count(), expected.length);
      };
      await activate('rugby', ['rugby_union', 'rugby_league']);
      assert.equal(await tile('bottleneck').getAttribute('aria-pressed'), 'true');
      assert.equal(await lanes.getByText(/incremental value is unproven/).count(), 1);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      await page.locator('#engine-analysis').screenshot({path: path.join(out, 'bottleneck-rugby-' + width + '.png')});
      if (width === 1440) {
        for (const sport of ['football', 'racing', 'tennis', 'nfl', 'darts', 'basketball', 'cricket', 'golf']) {
          await activate(sport, [sport]);
        }
        await activate('all', ['football', 'racing', 'tennis', 'nfl']);
      }
      await sportsRail.locator('button[data-sport="football"]').click();
      await tile('bottleneck').click();await tile('current').click();

      const menu = page.locator('#research-pages > summary');
      await menu.focus();
      await page.keyboard.press('Enter');
      const links = page.locator('#research-pages .research-page-groups a');
      await links.first().waitFor();
      if (width === 1440) {
        for (const url of await links.evaluateAll(nodes => nodes.map(node => node.href))) {
          const response = await page.request.get(url);
          assert.equal(response.status(), 200, url);
          assert.match(await response.text(), /<title>[^<]+<\/title>/i, url);
          routes.add(url.replace(base, ''));
        }
        await page.screenshot({path: path.join(out, 'research-pages-1440.png')});
      }
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      await page.keyboard.press('Escape');
      assert.equal(await menu.evaluate(node => !node.parentElement.open && document.activeElement === node), true);

      // Read the row and its Watch label together. A fixture title can be
      // visually suppressed at a responsive breakpoint, and the live desk
      // can replace the first row during an asynchronous snapshot refresh.
      const fixture = await page.locator('#events .desk-market-row[data-event-id]').evaluateAll(rows =>
        rows.map(row => {
          const button = [...row.querySelectorAll('button[aria-label]')].find(b => /^Watch\s+\S/.test(b.getAttribute('aria-label') || ''));
          return button && { fixtureId: row.dataset.eventId, label: button.getAttribute('aria-label'),
            start: row.querySelector('time')?.getAttribute('datetime') };
        }).find(row => row?.fixtureId && row.start) || null);
      assert(fixture, 'A source fixture must have a named Watch button');
      const {fixtureId, start, label} = fixture;
      const name = label.replace(/^Watch\s+/, '').trim();
      const fixtureRow = page.locator('#events .desk-market-row').filter({has:page.getByRole('button',{name:label,exact:true})});
      await fixtureRow.getByRole('button', {name:label, exact:true}).click();
      await watch.getByRole('heading', {name, exact:true}).waitFor();
      await watch.getByText(/No approved event-specific provider/).waitFor();
      assert.equal(await watch.locator('iframe').count(), 0);
      if (width === 390) await page.screenshot({path:path.join(out,'selected-watch-390.png')});
      await page.locator('#copy-event-link').click();
      const eventUrl = await page.evaluate(() => window.copiedLink);
      assert.equal(new URL(eventUrl).searchParams.get('watch'), 'desk:football:' + fixtureId);
      await page.reload();
      await watch.getByRole('heading', {name, exact:true}).waitFor();
      await page.evaluate(() => { window.denyCopy = true; });
      await page.locator('#copy-event-link').click();
      const field = page.locator('#dashboard-copy-value');
      assert.equal(await field.inputValue(), eventUrl);
      assert.equal(await field.evaluate(node => node.selectionEnd - node.selectionStart === node.value.length), true);
      await watch.getByRole('button', {name:'Close Watch'}).click();
      assert.equal(await watch.isVisible(), false);
      await page.goBack();
      await watch.getByRole('heading', {name, exact:true}).waitFor();
      if (width === 1440) {
        const approved = {event_key:'desk:football:' + fixtureId, sport:'football', event_time:start,
          approved:true, url:'https://www.youtube.com/watch?v=abcdefghijk', embed_allowed:true};
        await page.route('**/sports-watch/approved-events.json', route => route.fulfill({json:{version:1,events:[approved]}}));
        await page.route('https://www.youtube-nocookie.com/**', route => route.fulfill({body:'Controlled approved embed'}));
        await page.goto(eventUrl);
        await watch.getByRole('button', {name:'Copy provider link'}).click();
        assert.equal(await page.evaluate(() => window.copiedLink), approved.url);
        assert.equal(await watch.locator('iframe').count(), 0);
        await watch.getByRole('button', {name:'Load approved video'}).click();
        assert.equal(await watch.locator('iframe').getAttribute('src'), 'https://www.youtube-nocookie.com/embed/abcdefghijk');
        await page.reload();
        await page.evaluate(() => { window.denyCopy = true; });
        await watch.getByRole('button', {name:'Copy provider link'}).click();
        assert.equal(await field.inputValue(), approved.url);
        await page.evaluate(() => Object.defineProperty(navigator,'clipboard',{configurable:true,value:undefined}));
        await page.locator('#copy-event-link').click();
        assert.equal(await field.inputValue(), eventUrl);
        await page.unroute('**/sports-watch/approved-events.json');
        await page.route('**/sports-watch/approved-events.json', route => route.fulfill({json:{version:1,events:[{...approved,event_time:'2020-01-01T00:00:00Z'}]}}));
        await page.reload();
        await watch.getByText(/No approved event-specific provider/).waitFor();
        assert.equal(await watch.getByRole('button', {name:'Copy provider link'}).isVisible(), false);
        const missing = new URL(eventUrl);
        missing.searchParams.set('watch','desk:football:invalid');
        await page.goto(missing.href);
        await watch.getByText(/selected event is unavailable/).waitFor();
        assert.equal(await page.locator('#copy-event-link').isDisabled(), true);
      }
      assert.deepEqual(errors, []);
      await page.close();
    }
    console.log(JSON.stringify({viewports:sizes, routes:[...routes], copyAndWatch:'passed'}));
  } finally { await browser.close(); }
}
main().catch(error => { console.error(error); process.exitCode = 1; }).finally(() => server.close());
