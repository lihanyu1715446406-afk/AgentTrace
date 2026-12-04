// Real API read-only UI regression. No request interception, mock API, or business writes.
// Start Vite + the backend + headless Chrome on 9224. Optional env: BASE_URL,
// PROJECT_ID, PROJECT_API_KEY. Local demo credentials are read from the existing seed script.
import assert from 'node:assert/strict';
import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { connect } from './cdp.mjs';

const base = process.env.BASE_URL || 'http://127.0.0.1:5173';
const out = new URL('../.verify/', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1');
await mkdir(out, { recursive: true });
const api = async (path, headers = {}) => {
  const response = await fetch(`${base}/api${path}`, { headers });
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
  return response.json();
};
const projects = await api('/projects');
const projectId = process.env.PROJECT_ID || projects.find((p) => p.name === 'demo-project')?.project_id;
let key = process.env.PROJECT_API_KEY;
if (!key && projects.some((p) => p.project_id === projectId && p.name === 'demo-project')) {
  const source = await readFile(new URL('../../scripts/seed_demo_data.py', import.meta.url), 'utf8');
  key = source.match(/demo_key\s*=\s*"([^"]+)"/)?.[1];
}
assert(projectId && key, 'Supply PROJECT_ID and PROJECT_API_KEY for authenticated Trace verification');
const traces = await api(`/traces?project_id=${encodeURIComponent(projectId)}`, { 'X-API-Key': key });
const tasks = await api('/evaluation/tasks?limit=100');
const datasets = await api('/evaluation/datasets');
const details = await Promise.all(traces.map((t) => api(`/traces/${t.trace_id}?project_id=${encodeURIComponent(projectId)}`, { 'X-API-Key': key })));
const trace = details.sort((a, b) => b.spans.length - a.spans.length)[0];
assert(trace?.spans.length, 'No real spans available');
const task = tasks.find((t) => t.status === 'completed');
const dataset = datasets.find((d) => d.case_count > 0) || datasets[0];
const browser = await connect();
const checks = [];
const check = (name, value) => { assert(value, name); checks.push(name); console.log(`PASS ${name}`); };
const ready = () => browser.waitFor('!document.querySelector(".ant-skeleton") && Boolean(document.querySelector(".page-header, .trace-head, .ant-tabs"))');
try {
  await browser.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await browser.goto(`${base}/traces`);
  await browser.evaluate("localStorage.removeItem('agenttrace_api_key')");
  await browser.goto(`${base}/traces`);
  await browser.waitFor('document.body.innerText.includes("先连接一个项目")');
  await browser.clickText('配置连接');
  await browser.waitFor('Boolean(document.querySelector("#api-key-input"))');
  await browser.input('#api-key-input', key);
  await browser.clickText('保存', '.ant-modal button');
  await browser.waitFor(`Boolean(document.querySelector('a[href^="/traces/"]'))`);
  check('ProjectSwitcher saves real project key and loads authenticated traces', true);
  const routes = ['/', '/traces', `/traces/${trace.trace.trace_id}`, '/diagnose', '/knowledge', '/evaluation', '/evaluation/tasks', `/evaluation/tasks/${task.task_id}`, '/evaluation/datasets', `/evaluation/datasets/${dataset.dataset_id}`, '/evaluation/compare'];
  for (const width of [1440, 390]) {
    await browser.send('Emulation.setDeviceMetricsOverride', { width, height: width === 390 ? 844 : 900, deviceScaleFactor: 1, mobile: false });
    for (const theme of ['dark', 'light']) {
      await browser.evaluate(`localStorage.setItem('agenttrace_theme', '${theme}')`);
      for (const [index, route] of routes.entries()) {
        await browser.goto(base + route);
        await ready();
        await browser.evaluate('new Promise(r => setTimeout(r, 450))');
        const state = await browser.evaluate(`({ theme: document.documentElement.dataset.theme, width: innerWidth, scroll: document.documentElement.scrollWidth, header: document.querySelector('.app-header').getBoundingClientRect().height, alerts: [...document.querySelectorAll('.ant-alert-error')].map(e => e.innerText) })`);
        check(`${width} ${theme} ${route}: theme / 52px header / no overflow / no error`, state.theme === theme && state.header === 52 && state.scroll <= state.width && state.alerts.length === 0);
        await browser.screenshot(`${out}/screens/${width}-${theme}-${index}.png`);
      }
    }
  }
  await browser.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await browser.goto(`${base}/traces/${trace.trace.trace_id}`);
  await browser.waitFor('Boolean(document.querySelector(".ws-row:not(.ws-row--head)"))');
  await browser.evaluate('document.querySelector(".ws-legend__item").click()');
  check('Waterfall legend toggles highlight', await browser.evaluate('document.querySelector(".ws-legend__item").getAttribute("aria-pressed") === "true"'));
  await browser.evaluate('document.querySelector(".ws-legend__item").click()');
  check('Waterfall legend restores all types', await browser.evaluate('!document.querySelector(".ws-row--dimmed")'));
  const rect = await browser.evaluate('(() => { const r = document.querySelector(".ws-row:not(.ws-row--head) .ws-track").getBoundingClientRect(); return {x:r.x+r.width/2,y:r.y+r.height/2}; })()');
  await browser.send('Input.dispatchMouseEvent', { type: 'mouseMoved', ...rect });
  check('Waterfall cursor is 1px and visible on hover', await browser.evaluate('document.querySelector(".ws-inner--cursor") && getComputedStyle(document.querySelector(".ws-track"), "::after").width === "1px"'));
  check('Duration share uses real trace duration', await browser.evaluate('Boolean(document.querySelector(".ws-dur__share")?.textContent.includes("%"))'));
  if (trace.spans.some((s) => s.parent_span_id)) {
    await browser.clickText('全部折叠');
    const collapsedCount = await browser.evaluate('document.querySelectorAll(".ws-row:not(.ws-row--head)").length');
    check('Collapse hides descendants', collapsedCount < trace.spans.length);
    await browser.clickText('全部展开');
    check('Expand restores real spans', await browser.evaluate(`document.querySelectorAll('.ws-row:not(.ws-row--head)').length === ${trace.spans.length}`));
  }
  await browser.evaluate('document.querySelector(".ws-row:not(.ws-row--head)").click()');
  await browser.waitFor('Boolean(document.querySelector(".ant-drawer-open .span-stepper"))');
  const first = await browser.evaluate('document.querySelector(".detail-drawer__sub").textContent');
  if (trace.spans.length > 1) {
    await browser.clickText('下一个', '.span-stepper button');
    check('Drawer next span', await browser.evaluate(`document.querySelector('.detail-drawer__sub').textContent !== ${JSON.stringify(first)}`));
    await browser.send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'ArrowUp', code: 'ArrowUp', windowsVirtualKeyCode: 38 });
    await browser.send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'ArrowUp', code: 'ArrowUp', windowsVirtualKeyCode: 38 });
    check('Drawer ArrowUp returns to previous span', await browser.evaluate(`document.querySelector('.detail-drawer__sub').textContent === ${JSON.stringify(first)}`));
  }
  await browser.screenshot(`${out}/screens/trace-drawer.png`);
  await browser.goto(`${base}/traces?q=demo&status=failed&keep=1`);
  await ready();
  check('Trace URL initializes filters', await browser.evaluate('document.querySelector(".explorer-toolbar input").value === "demo"'));
  await browser.input('.explorer-toolbar input', '002');
  check('Trace search updates URL and preserves unrelated query', await browser.evaluate('new URLSearchParams(location.search).get("q") === "002" && new URLSearchParams(location.search).get("keep") === "1"'));
  await browser.goto(`${base}/evaluation/tasks?status=completed&q=ci&create=1&keep=1`);
  await browser.waitFor('Boolean(document.querySelector(".ant-modal"))');
  check('Task URL preserves create=1 modal', true);
  await browser.clickText('取消', '.ant-modal button');
  check('Closing create keeps filters', await browser.evaluate('!new URLSearchParams(location.search).has("create") && new URLSearchParams(location.search).get("q") === "ci"'));
  const ids = tasks.filter((t) => t.status === 'completed').slice(0,2).map((t) => t.task_id);
  await browser.goto(`${base}/evaluation/compare?tasks=${ids.join(',')}&metric=cost&dataset_id=&keep=1`);
  await ready();
  check('Compare URL selections survive load', await browser.evaluate(`new URLSearchParams(location.search).get('tasks') === ${JSON.stringify(ids.join(','))} && new URLSearchParams(location.search).get('dataset_id') === ''`));
  await browser.goto(`${base}/evaluation/compare?tasks=&dataset_id=`);
  await ready();
  check('Compare explicit empty selection is not overwritten', await browser.evaluate('document.body.innerText.includes("至少选择两个已完成任务") && new URLSearchParams(location.search).get("tasks") === ""'));
  const errors = browser.events.filter((e) => e.method === 'Runtime.exceptionThrown' || e.method === 'Runtime.consoleAPICalled' && e.params.type === 'error' || e.method === 'Log.entryAdded' && e.params.entry.level === 'error');
  await writeFile(`${out}/ui-results.json`, JSON.stringify({ checks, errors, realData: { traceCount: traces.length, spanCount: trace.spans.length, taskCount: tasks.length, datasetCount: datasets.length } }, null, 2));
  check('No browser exceptions or console errors', errors.length === 0);
} catch (error) {
  await browser.screenshot(`${out}/screens/failure.png`);
  const page = await browser.evaluate('({url:location.href, text:document.body.innerText.slice(0,6000)})');
  await writeFile(`${out}/failure.json`, JSON.stringify({ error: error.message, page, checks }, null, 2));
  throw error;
} finally { await browser.close(); }
