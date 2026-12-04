// Isolated regression harness; not imported by the application or production build.
import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { useAsync } from "../src/hooks/useAsync";
import { ReportContent } from "../src/components/ReportContent";
import { TraceWaterfall } from "../src/components/TraceWaterfall";
import type { SpanDetail } from "../src/types";
import "antd/dist/reset.css";
import "../src/styles/tokens.css";
import "../src/styles/app.css";

const fixtureSpan = (id: string, parent: string | null, type: string): SpanDetail => ({
  span_id: id, parent_span_id: parent, trace_id: "tr-fixture", name: `Test fixture ${id}`,
  span_type: type, status: "success", started_at: "2026-01-01T00:00:00Z", ended_at: "2026-01-01T00:00:01Z",
  duration_ms: 1000, input: null, output: null, error: null,
});
const treeFixture = [fixtureSpan("parent", null, "agent"), fixtureSpan("child", "parent", "llm"), fixtureSpan("leaf", "child", "tool")];
const cycleFixture = [fixtureSpan("a", "b", "agent"), fixtureSpan("b", "a", "llm")];

const requests: Array<{ resolve: (value: string) => void; reject: (error: Error) => void }> = [];
const controls = { requests, reload: () => {}, change: () => {}, disable: () => {}, state: {} };
Object.assign(window, { hookRegression: controls });

function Harness() {
  const [scope, setScope] = useState(0);
  const [enabled, setEnabled] = useState(true);
  const state = useAsync(() => new Promise<string>((resolve, reject) => requests.push({ resolve, reject })), [scope], { enabled });
  Object.assign(controls, { state, reload: state.reload, change: () => setScope((v) => v + 1), disable: () => setEnabled(false) });
  return <>
    <h1>Isolated regression harness — no business data</h1>
    <output>{JSON.stringify({ ...state, count: requests.length })}</output>
    <ReportContent text={'# Report\n\n**Evidence**: tr-test_001, `tr-next-002`.\n\n- First\n- Second\n\n3. Ordered\n\n<script>window.injected=true</script>\n\n```html\n<img src=x onerror="window.injected=true">\n```'} />
    <section id="tree-fixture"><h2>Nested tree fixture</h2><TraceWaterfall spans={treeFixture} traceStartedAt={treeFixture[0].started_at} traceDurationMs={2000} onSelect={() => {}} /></section>
    <section id="cycle-fixture"><h2>Invalid cycle fixture</h2><TraceWaterfall spans={cycleFixture} traceStartedAt={cycleFixture[0].started_at} traceDurationMs={0} onSelect={() => {}} /></section>
  </>;
}

createRoot(document.getElementById("root")!).render(<React.StrictMode><BrowserRouter><Harness /></BrowserRouter></React.StrictMode>);
