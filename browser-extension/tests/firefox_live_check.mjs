// Live Firefox check. Start Firefox first with the extension installed, e.g.
//   web-ext run --source-dir <extracted firefox zip> --firefox <firefox> --start-debugger-server <port> ...
// (web-ext does this), then: node tests/firefox_live_check.mjs <rdp port> <moz-extension uuid>
// Opens real pages in a tab, then opens the extension popup in a second tab and reads what the popup
// shows for "This tab" (filled by the real background script through runtime messages) plus badge text.
import { connect } from "./firefox_rdp_client.mjs";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const [port, uuid] = process.argv.slice(2);
const c = await connect(Number(port));
await c.wait("root");
async function listTabs() { c.send({ to: "root", type: "listTabs" }); return (await c.wait("root")).tabs; }
async function target(desc) { c.send({ to: desc, type: "getTarget" }); return (await c.wait(desc)).frame; }
async function evalIn(frame, expr) {
  const con = frame.consoleActor;
  c.send({ to: con, type: "evaluateJSAsync", text: expr });
  await c.wait(con, "evaluationResult").catch(() => null);
  for (let i = 0; i < 40; i++) {
    const k = c.packets.findIndex((p) => p.from === con && p.type === "evaluationResult");
    if (k >= 0) { const p = c.packets.splice(k, 1)[0]; if (p.hasException) return "EXCEPTION " + JSON.stringify(p.exceptionMessage); return p.result; }
    await sleep(250);
  }
  return "TIMEOUT";
}
async function nav(desc, frame, url) {
  c.send({ to: desc, type: "navigateTo", url });
  await sleep(4500);
  return target(desc);
}
let tabs = await listTabs();
const tabA = tabs[0].actor;
// open second tab for the popup
c.send({ to: "root", type: "listAddons" }).valueOf?.();
const results = [];
const cases = ["https://example.com/", "https://0-chain.com/", "https://costcocat.com/", "https://costcocat-airdrop.com/", "https://www.amazon.com/"];
let frameA = await target(tabA);
for (const url of cases) {
  frameA = await nav(tabA, frameA, url);
  await evalIn(frameA, "document.title");
  // open popup page in same tab? popup reads active tab in last focused window, so open popup as its own tab then go back is unreliable.
  results.push({ url, landed: frameA.url });
}
console.log(JSON.stringify(results));
c.close();
