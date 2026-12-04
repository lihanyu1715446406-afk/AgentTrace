// Real backend interactions. Opens forms without submitting destructive or evaluation actions.
// RUN_DIAGNOSE=1 additionally submits one real diagnosis (may call configured LLM providers).
import assert from 'node:assert/strict';
import { writeFile } from 'node:fs/promises';
import { connect } from './cdp.mjs';
const b = await connect();
const base = 'http://127.0.0.1:5173';
const checks = [];
const check = async (name, expression = 'true') => { assert(await b.evaluate(expression), name); checks.push(name); console.log(`PASS ${name}`); };
const settle = () => b.evaluate('new Promise(r => setTimeout(r, 400))');
const closeModal = async () => { await b.clickText('取消', '.ant-modal button'); await settle(); };
try {
  await b.send('Emulation.setDeviceMetricsOverride', { width:1440, height:900, deviceScaleFactor:1, mobile:false });
  await b.goto(base);
  await b.evaluate("localStorage.setItem('agenttrace_theme','light'); localStorage.setItem('agenttrace_sider_collapsed','0')");
  await b.goto(base);
  await b.waitFor('Boolean(document.querySelector(".stat-card"))');
  await b.clickText('深色模式', '.sider-action');
  await check('Theme button switches to dark', 'document.documentElement.dataset.theme === "dark"');
  await b.clickText('收起侧栏'); await settle();
  await check('Collapsed navigation hides group labels', 'document.querySelector(".app-sider").getBoundingClientRect().width === 64 && getComputedStyle(document.querySelector(".ant-menu-item-group-title")).height === "1px"');
  await b.goto(base); await settle();
  await check('Theme and collapse preferences persist', 'document.documentElement.dataset.theme === "dark" && document.querySelector(".app-sider").getBoundingClientRect().width === 64');
  await b.evaluate(`document.querySelector('button[aria-label="展开侧栏"]').click()`); await settle();
  await b.send('Input.dispatchKeyEvent', { type:'keyDown', key:'k', code:'KeyK', modifiers:2, windowsVirtualKeyCode:75 });
  await b.send('Input.dispatchKeyEvent', { type:'keyUp', key:'k', code:'KeyK', modifiers:2, windowsVirtualKeyCode:75 });
  await b.waitFor('Boolean(document.querySelector(".cmd-palette__search input"))');
  await check('Ctrl+K command palette opens', 'Boolean(document.querySelector(".ant-modal"))');
  await b.send('Input.dispatchKeyEvent', { type:'keyDown', key:'Escape', code:'Escape', windowsVirtualKeyCode:27 });
  await b.send('Input.dispatchKeyEvent', { type:'keyUp', key:'Escape', code:'Escape', windowsVirtualKeyCode:27 }); await settle();
  await b.evaluate(`window.kpiNode = document.querySelector('.stat-card'); window.skeletonSeen=false; window.refreshObserver=new MutationObserver(()=>{ if(document.querySelector('.ant-skeleton'))window.skeletonSeen=true; }); refreshObserver.observe(document.querySelector('.app-content'),{childList:true,subtree:true})`);
  await b.clickText('刷新'); await settle();
  await check('Real Overview refresh preserves KPI DOM without skeleton', 'window.kpiNode === document.querySelector(".stat-card") && !window.skeletonSeen');
  await b.evaluate('refreshObserver.disconnect()');
  await b.clickText('30 天', '.ant-segmented-item'); await settle();
  await check('Overview 30-day selection renders real charts', 'document.querySelectorAll(".echarts-for-react canvas").length >= 2');
  await b.screenshot(new URL('../.verify/screens/overview-real-charts.png', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/,'$1'));
  await b.goto(`${base}/evaluation/tasks?create=1`);
  await b.waitFor('Boolean(document.querySelector(".ant-modal"))');
  await b.clickText('创建', '.ant-modal button');
  await b.waitFor('Boolean(document.querySelector(".ant-form-item-explain-error"))');
  await check('Create task required-field validation works'); await closeModal();
  const tasks = await (await fetch(`${base}/api/evaluation/tasks?limit=100`)).json();
  const task = tasks.find(t=>t.status==='completed');
  await b.goto(`${base}/evaluation/tasks/${task.task_id}`);
  await b.waitFor('Boolean(document.querySelector(".ant-table-tbody button"))');
  await b.clickText('详情', '.ant-table-tbody button');
  await b.waitFor('Boolean(document.querySelector(".ant-drawer-open"))'); await settle();
  for (const tab of ['概览','指标','工具调用','计划与重试','检索证据']) {
    await b.clickText(tab, '.ant-drawer [role=tab]'); await settle();
    await check(`CaseResultDrawer ${tab} tab`, `document.querySelector('.ant-drawer [role=tab][aria-selected=true]').textContent.includes(${JSON.stringify(tab)})`);
  }
  await b.goto(`${base}/evaluation/datasets`);
  await b.waitFor('Boolean(document.querySelector(".page-header"))');
  await b.clickText('新建数据集'); await b.waitFor('Boolean(document.querySelector(".ant-modal"))');
  await check('Dataset create modal opens'); await closeModal();
  const datasets = await (await fetch(`${base}/api/evaluation/datasets`)).json();
  const dataset = datasets.find(d=>d.case_count>0);
  await b.goto(`${base}/evaluation/datasets/${dataset.dataset_id}`);
  await b.waitFor('Boolean(document.querySelector(".explorer-toolbar"))');
  await b.clickText('导入', '.page-header button'); await b.waitFor('Boolean(document.querySelector(".ant-modal"))');
  await b.clickText('填入 JSON 示例', '.ant-modal button');
  await check('Import example populates editable JSON', 'document.querySelector(".ant-modal textarea").value.includes("query")'); await closeModal();
  await b.clickText('新增用例', '.page-header button'); await b.waitFor('Boolean(document.querySelector(".ant-modal"))');
  await check('Case editor opens with original fields', 'document.querySelectorAll(".ant-modal .ant-form-item").length > 5'); await closeModal();
  for (const format of ['json','csv']) {
    const response = await fetch(`${base}/api/evaluation/datasets/${dataset.dataset_id}/export?format=${format}`);
    assert(response.ok && (await response.text()).length > 0, `Dataset export ${format}`);
    checks.push(`Dataset export ${format}`);
  }
  await b.send('Emulation.setDeviceMetricsOverride', { width:390, height:844, deviceScaleFactor:1, mobile:false });
  await b.goto(`${base}/traces/tr-demo-001`);
  await b.waitFor('Boolean(document.querySelector(".ws-row:not(.ws-row--head)"))');
  await b.evaluate('document.querySelector(".ws-row:not(.ws-row--head)").click()'); await settle();
  await check('Mobile Span drawer fits viewport', 'document.querySelector(".ant-drawer-content-wrapper").getBoundingClientRect().width <= 390 && document.querySelector(".span-stepper").getBoundingClientRect().right <= 390');
  await b.clickText('下一个', '.span-stepper button'); await settle();
  await b.screenshot(new URL('../.verify/screens/mobile-span-drawer.png', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/,'$1'));
  await b.goto(`${base}/diagnose`); await b.waitFor('Boolean(document.querySelector(".diagnose-example"))');
  await b.clickText('分析 trace', '.diagnose-example');
  await check('Diagnosis template fills without submitting', 'document.querySelector("textarea").value.includes("tr-demo-001") && !document.querySelector(".diagnose-loading")');
  await b.evaluate('document.querySelector(".mobile-nav-btn").click()'); await settle();
  await check('Mobile navigation opens', 'Boolean(document.querySelector(".ant-drawer-open .ant-menu"))');
  await b.clickText('浅色模式', '.ant-drawer .sider-action');
  await check('Mobile theme button switches to light', 'document.documentElement.dataset.theme === "light"');
  await b.goto(`${base}/diagnose`);
  if (process.env.RUN_DIAGNOSE === '1') {
    await b.send('Emulation.setDeviceMetricsOverride', { width:1440, height:900, deviceScaleFactor:1, mobile:false });
    await b.waitFor('Boolean(document.querySelector("textarea"))');
    await b.input('textarea', '分析 trace tr-demo-002 为什么失败，请引用 Trace ID 并给出简洁修复建议。');
    await b.clickText('开始诊断'); console.log('RUNNING real diagnosis request');
    await b.waitFor('Boolean(document.querySelector("#diagnosis-report, .ant-alert-error"))', 180000);
    await check('Real diagnosis produces pipeline and structured report', 'Boolean(document.querySelector("#diagnosis-report .report-content"))');
    await b.clickText('查看分析', '.pipeline-node'); await settle();
    await check('Pipeline focuses analysis evidence', 'document.activeElement.id.startsWith("diagnosis-analysis-")');
    await b.clickText('最终报告', '.pipeline-node'); await settle();
    await check('Pipeline focuses final report', 'document.activeElement.id === "diagnosis-report"');
    await check('Real report contains navigable trace evidence', 'Boolean(document.querySelector(".report-content a[href*=tr-demo-002]"))');
    await check('Real result saved to labeled local history', 'JSON.parse(localStorage.getItem("agenttrace_diagnose_history")).length > 0');
    await b.screenshot(new URL('../.verify/screens/diagnosis-real-report.png', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/,'$1'));
  }
  const errors=b.events.filter(e=>e.method==='Runtime.exceptionThrown'||e.method==='Runtime.consoleAPICalled'&&e.params.type==='error'||e.method==='Log.entryAdded'&&e.params.entry.level==='error');
  await writeFile(new URL('../.verify/interaction-results.json',import.meta.url),JSON.stringify({checks,errors},null,2));
  assert.equal(errors.length,0,'No console errors during interactions');
} catch(error) {
  await writeFile(new URL('../.verify/interaction-failure.json',import.meta.url), JSON.stringify({error:error.message,checks,page:await b.evaluate('document.body.innerText.slice(0,5000)')},null,2)); throw error;
} finally { await b.close(); }
