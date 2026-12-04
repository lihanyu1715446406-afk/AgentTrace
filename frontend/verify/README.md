# 前端阶段六验收脚本

使用 Node 22+ 原生 WebSocket 与 Chrome DevTools Protocol，未添加 npm 依赖。所有 API 回归读取正在运行的后端；不会拦截接口或替换业务响应。

## 启动

在项目现有后端及数据库可用的前提下，运行 `frontend/` 的 `npm run dev -- --host 127.0.0.1`。为 Chrome 单独指定临时配置目录和调试端口：

```powershell
Start-Process -FilePath 'C:/Program Files/Google/Chrome/Application/chrome.exe' -ArgumentList @('--headless=new','--disable-gpu','--no-first-run','--remote-debugging-port=9224','--user-data-dir=C:/Users/LIHANYU/Desktop/AgentTrace/frontend/.verify/chrome-profile','about:blank') -WindowStyle Hidden
```

从 `frontend/` 运行：

```powershell
node verify/verify-ui.mjs
node verify/verify-components.mjs
node verify/verify-interactions.mjs
```

`verify-ui.mjs` 支持 `BASE_URL`、`PROJECT_ID`、`PROJECT_API_KEY` 环境变量。只有后端确实存在 `demo-project` 时，才尝试从仓库原有 seed 脚本读取该演示项目的凭证；不会执行 seed 脚本或打印密钥。其他项目需配置环境变量。脚本使用独立 Chrome 配置，经 ProjectSwitcher 保存凭证；不会读取日常浏览器配置。

`verify-interactions.mjs` 使用上一脚本建立的连接状态；当前回归针对本机既有 demo-project 数据。它只打开创建/编辑/导入表单并测试校验、读取 JSON/CSV 导出，不提交评测或数据集写操作。若需要额外提交一次真实诊断：

```powershell
$env:RUN_DIAGNOSE='1'
node verify/verify-interactions.mjs
```

该选项调用真实 `/diagnose`，可能使用后端配置的 LLM 服务；成功结果保存在这个测试浏览器的本地诊断历史中。

`verify-components.mjs` 打开独立 `verify/harness.html`，测试 useAsync 请求竞态、刷新语义、安全报告渲染、父子折叠及循环引用。夹具明确标注为测试数据，入口不在产品路由中，且不会打入生产包。

## 证据与边界

结果与截图在 `frontend/.verify/`，此目录由前端 `.gitignore` 排除，包括临时 Chrome 配置。生产构建不包含验证入口。

本次测试没有验证评测完整运行生命周期或数据集写入事务；没有测试生产部署。详见 `frontend/UI_UX_ACCEPTANCE.md`。浏览器脚本失败时会输出失败位置和本地截图；失败快照可能仍保留，最终结果以各 `*-results.json` 为准。
