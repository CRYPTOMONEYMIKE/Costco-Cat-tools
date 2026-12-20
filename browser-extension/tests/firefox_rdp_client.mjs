// Minimal Firefox DevTools protocol (RDP) client: root actor -> listTabs -> navigate a tab -> evaluate.
import net from "node:net";
export function connect(port) {
  return new Promise((resolve, reject) => {
    const sock = net.connect(port, "127.0.0.1");
    let buf = Buffer.alloc(0);
    const waiters = [];
    const packets = [];
    sock.on("data", (d) => {
      buf = Buffer.concat([buf, d]);
      for (;;) {
        const i = buf.indexOf(":");
        if (i < 0) break;
        const len = parseInt(buf.slice(0, i).toString(), 10);
        if (buf.length < i + 1 + len) break;
        const pkt = JSON.parse(buf.slice(i + 1, i + 1 + len).toString());
        buf = buf.slice(i + 1 + len);
        const w = waiters.findIndex((x) => x.from === pkt.from && (!x.type || x.type === pkt.type));
        if (w >= 0) waiters.splice(w, 1)[0].resolve(pkt); else packets.push(pkt);
      }
    });
    sock.on("error", reject);
    const api = {
      packets,
      send(obj) { const s = JSON.stringify(obj); sock.write(`${Buffer.byteLength(s)}:${s}`); },
      wait(from, type, ms = 20000) {
        const k = packets.findIndex((p) => p.from === from && (!type || p.type === type));
        if (k >= 0) return Promise.resolve(packets.splice(k, 1)[0]);
        return new Promise((res, rej) => { const w = { from, type, resolve: res }; waiters.push(w); setTimeout(() => rej(new Error("timeout waiting " + from + " " + type)), ms); });
      },
      close() { sock.end(); },
    };
    sock.on("connect", () => resolve(api));
  });
}
