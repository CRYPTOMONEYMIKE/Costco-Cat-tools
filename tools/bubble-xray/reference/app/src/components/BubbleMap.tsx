import { useEffect, useMemo, useRef, useState } from "react";
import { clusterHue } from "../lib/clusters";
import { formatPct, shortenAddress } from "../lib/format";
import type { HolderAnalysis, HolderNode } from "../lib/types";

type SimNode = {
  id: string;
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
};

type View = { x: number; y: number; k: number };

type Props = {
  analysis: HolderAnalysis;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
};

const WIDTH = 720;
const HEIGHT = 520;

function radiusFor(pct: number, maxPct: number): number {
  const t = Math.sqrt(Math.max(pct, 0.05) / Math.max(maxPct, 0.05));
  return 14 + t * 34;
}

function nodeFill(node: HolderNode): string {
  if (node.role === "infra") return "#4ec3d4";
  if (node.role === "cluster") return `hsl(${clusterHue(node.clusterIndex ?? 0)} 78% 58%)`;
  return "#d8c39a";
}

function seedNodes(nodes: HolderNode[]): SimNode[] {
  const maxPct = Math.max(...nodes.map((node) => node.pct), 0.1);
  return nodes.map((node, index) => {
    const angle = (index / Math.max(nodes.length, 1)) * Math.PI * 2;
    const ring = 90 + (index % 4) * 36;
    return {
      id: node.id,
      x: WIDTH / 2 + Math.cos(angle) * ring,
      y: HEIGHT / 2 + Math.sin(angle) * ring,
      vx: 0,
      vy: 0,
      r: radiusFor(node.pct, maxPct),
    };
  });
}

export default function BubbleMap({ analysis, selectedId, onSelect }: Props) {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const nodesRef = useRef<SimNode[]>([]);
  const dragRef = useRef<{ id: string | null; pan: boolean; lx: number; ly: number } | null>(null);
  const pinchRef = useRef<{ dist: number; k: number } | null>(null);
  const [simNodes, setSimNodes] = useState<SimNode[]>([]);
  const [view, setView] = useState<View>({ x: 0, y: 0, k: 1 });
  const viewRef = useRef(view);
  const kickRef = useRef<() => void>(() => {});
  viewRef.current = view;

  const publishNodes = () => {
    setSimNodes(nodesRef.current.map((node) => ({ ...node })));
  };

  const nodeMap = useMemo(() => {
    const map = new Map<string, HolderNode>();
    for (const node of analysis.nodes) map.set(node.id, node);
    return map;
  }, [analysis.nodes]);

  useEffect(() => {
    nodesRef.current = seedNodes(analysis.nodes);
    setSimNodes(nodesRef.current.map((node) => ({ ...node })));
    setView({ x: 0, y: 0, k: 1 });
  }, [analysis]);

  useEffect(() => {
    let frame = 0;
    let alive = true;
    let running = false;
    let quietFrames = 0;
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const tick = () => {
      if (!alive) return;
      running = true;
      const nodes = nodesRef.current;
      const byId = new Map(nodes.map((node) => [node.id, node]));
      for (let i = 0; i < nodes.length; i += 1) {
        const a = nodes[i]!;
        for (let j = i + 1; j < nodes.length; j += 1) {
          const b = nodes[j]!;
          let dx = a.x - b.x;
          let dy = a.y - b.y;
          let dist = Math.hypot(dx, dy) || 0.01;
          const minDist = a.r + b.r + 10;
          const force = dist < minDist ? (minDist - dist) * 0.08 : 180 / (dist * dist);
          dx /= dist;
          dy /= dist;
          a.vx += dx * force;
          a.vy += dy * force;
          b.vx -= dx * force;
          b.vy -= dy * force;
        }
      }

      for (const edge of analysis.edges) {
        const a = byId.get(edge.source);
        const b = byId.get(edge.target);
        if (!a || !b) continue;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const dist = Math.hypot(dx, dy) || 0.01;
        const pull = (dist - (a.r + b.r + 28)) * 0.012;
        a.vx += (dx / dist) * pull;
        a.vy += (dy / dist) * pull;
        b.vx -= (dx / dist) * pull;
        b.vy -= (dy / dist) * pull;
      }

      const clusters = new Map<string, SimNode[]>();
      for (const sim of nodes) {
        const meta = nodeMap.get(sim.id);
        if (!meta?.clusterId) continue;
        const list = clusters.get(meta.clusterId) ?? [];
        list.push(sim);
        clusters.set(meta.clusterId, list);
      }
      for (const members of clusters.values()) {
        const cx = members.reduce((sum, node) => sum + node.x, 0) / members.length;
        const cy = members.reduce((sum, node) => sum + node.y, 0) / members.length;
        for (const member of members) {
          member.vx += (cx - member.x) * 0.01;
          member.vy += (cy - member.y) * 0.01;
        }
      }

      let energy = 0;
      for (const node of nodes) {
        if (dragRef.current?.id === node.id) {
          node.vx = 0;
          node.vy = 0;
          continue;
        }
        node.vx += (WIDTH / 2 - node.x) * 0.004;
        node.vy += (HEIGHT / 2 - node.y) * 0.004;
        node.vx *= 0.82;
        node.vy *= 0.82;
        node.x += node.vx;
        node.y += node.vy;
        node.x = Math.max(node.r + 8, Math.min(WIDTH - node.r - 8, node.x));
        node.y = Math.max(node.r + 8, Math.min(HEIGHT - node.r - 8, node.y));
        energy += Math.hypot(node.vx, node.vy);
      }

      setSimNodes(nodes.map((node) => ({ ...node })));

      if (reduceMotion) {
        running = false;
        return;
      }

      if (!dragRef.current && energy < 0.2) quietFrames += 1;
      else quietFrames = 0;

      if (quietFrames < 10) {
        frame = window.requestAnimationFrame(tick);
      } else {
        running = false;
      }
    };

    const kick = () => {
      if (!alive || running) return;
      quietFrames = 0;
      running = true;
      frame = window.requestAnimationFrame(tick);
    };

    kickRef.current = kick;
    kick();
    return () => {
      alive = false;
      running = false;
      window.cancelAnimationFrame(frame);
    };
  }, [analysis.edges, nodeMap]);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;

    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const rect = svg.getBoundingClientRect();
      const cx = ((event.clientX - rect.left) / rect.width) * WIDTH;
      const cy = ((event.clientY - rect.top) / rect.height) * HEIGHT;
      zoomAt(event.deltaY > 0 ? 0.9 : 1.1, cx, cy);
    };

    const onTouchMove = (event: TouchEvent) => {
      if (event.touches.length !== 2 || !pinchRef.current) return;
      event.preventDefault();
      const a = event.touches[0];
      const b = event.touches[1];
      if (!a || !b) return;
      const dist = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
      if (dist <= 0 || pinchRef.current.dist <= 0) return;
      const next = pinchRef.current.k * (dist / pinchRef.current.dist);
      if (!Number.isFinite(next)) return;
      setView((current) => ({ ...current, k: Math.max(0.45, Math.min(3.2, next)) }));
    };

    const clearPinch = () => {
      pinchRef.current = null;
    };

    svg.addEventListener("wheel", onWheel, { passive: false });
    svg.addEventListener("touchmove", onTouchMove, { passive: false });
    svg.addEventListener("touchend", clearPinch);
    svg.addEventListener("touchcancel", clearPinch);
    return () => {
      svg.removeEventListener("wheel", onWheel);
      svg.removeEventListener("touchmove", onTouchMove);
      svg.removeEventListener("touchend", clearPinch);
      svg.removeEventListener("touchcancel", clearPinch);
    };
  }, []);

  function clientToWorld(clientX: number, clientY: number): { x: number; y: number } {
    const svg = svgRef.current;
    if (!svg) return { x: 0, y: 0 };
    const rect = svg.getBoundingClientRect();
    const sx = ((clientX - rect.left) / rect.width) * WIDTH;
    const sy = ((clientY - rect.top) / rect.height) * HEIGHT;
    const current = viewRef.current;
    return {
      x: (sx - current.x) / current.k,
      y: (sy - current.y) / current.k,
    };
  }

  function zoomAt(factor: number, cx = WIDTH / 2, cy = HEIGHT / 2) {
    setView((current) => {
      const k = Math.max(0.45, Math.min(3.2, current.k * factor));
      const x = cx - ((cx - current.x) * k) / current.k;
      const y = cy - ((cy - current.y) * k) / current.k;
      return { x, y, k };
    });
  }

  function onPointerDown(event: React.PointerEvent<SVGSVGElement>) {
    if (pinchRef.current) return;
    const world = clientToWorld(event.clientX, event.clientY);
    const hit = [...nodesRef.current]
      .reverse()
      .find((node) => Math.hypot(node.x - world.x, node.y - world.y) <= node.r + 2);
    (event.currentTarget as SVGSVGElement).setPointerCapture(event.pointerId);
    if (hit) {
      dragRef.current = { id: hit.id, pan: false, lx: world.x, ly: world.y };
      onSelect(hit.id);
      kickRef.current();
    } else {
      dragRef.current = { id: null, pan: true, lx: event.clientX, ly: event.clientY };
    }
  }

  function onPointerMove(event: React.PointerEvent<SVGSVGElement>) {
    if (pinchRef.current) return;
    const drag = dragRef.current;
    if (!drag) return;
    if (drag.pan) {
      const svg = svgRef.current;
      if (!svg) return;
      const rect = svg.getBoundingClientRect();
      const dx = ((event.clientX - drag.lx) / rect.width) * WIDTH;
      const dy = ((event.clientY - drag.ly) / rect.height) * HEIGHT;
      drag.lx = event.clientX;
      drag.ly = event.clientY;
      setView((current) => ({ ...current, x: current.x + dx, y: current.y + dy }));
      return;
    }
    if (!drag.id) return;
    const world = clientToWorld(event.clientX, event.clientY);
    const node = nodesRef.current.find((item) => item.id === drag.id);
    if (!node) return;
    node.x = world.x;
    node.y = world.y;
    node.vx = 0;
    node.vy = 0;
    publishNodes();
    kickRef.current();
  }

  function onPointerUp() {
    dragRef.current = null;
    kickRef.current();
  }

  function onTouchStart(event: React.TouchEvent<SVGSVGElement>) {
    if (event.touches.length === 2) {
      const a = event.touches[0]!;
      const b = event.touches[1]!;
      const dist = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
      dragRef.current = null;
      pinchRef.current = {
        dist,
        k: viewRef.current.k,
      };
    }
  }

  function onTouchEnd() {
    pinchRef.current = null;
  }

  function onKeyDown(event: React.KeyboardEvent<SVGSVGElement>) {
    if (event.key === "+" || event.key === "=") {
      event.preventDefault();
      zoomAt(1.12);
    } else if (event.key === "-" || event.key === "_") {
      event.preventDefault();
      zoomAt(0.88);
    } else if (event.key === "0") {
      event.preventDefault();
      setView({ x: 0, y: 0, k: 1 });
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      setView((current) => ({ ...current, x: current.x + 24 }));
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      setView((current) => ({ ...current, x: current.x - 24 }));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setView((current) => ({ ...current, y: current.y + 24 }));
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      setView((current) => ({ ...current, y: current.y - 24 }));
    } else if (event.key === "Escape") {
      onSelect(null);
    }
  }

  const positions = new Map(simNodes.map((node) => [node.id, node]));

  return (
    <div className="map-shell">
      <div className="map-toolbar" role="toolbar" aria-label="Bubble map controls">
        <button type="button" onClick={() => zoomAt(1.15)} aria-label="Zoom in">
          Zoom +
        </button>
        <button type="button" onClick={() => zoomAt(0.87)} aria-label="Zoom out">
          Zoom −
        </button>
        <button type="button" onClick={() => setView({ x: 0, y: 0, k: 1 })}>
          Reset view
        </button>
      </div>
      <svg
        ref={svgRef}
        className="bubble-map"
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="application"
        tabIndex={0}
        aria-label="Interactive holder bubble map. Drag bubbles, pinch or use zoom buttons, arrow keys to pan."
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onTouchStart={onTouchStart}
        onTouchEnd={onTouchEnd}
        onTouchCancel={onTouchEnd}
        onKeyDown={onKeyDown}
      >
        <rect width={WIDTH} height={HEIGHT} className="map-bg" />
        <g transform={`translate(${view.x} ${view.y}) scale(${view.k})`}>
          {analysis.edges.map((edge) => {
            const a = positions.get(edge.source);
            const b = positions.get(edge.target);
            if (!a || !b) return null;
            return (
              <line
                key={`${edge.source}-${edge.target}`}
                x1={a.x}
                y1={a.y}
                x2={b.x}
                y2={b.y}
                className="cluster-link"
              />
            );
          })}
          {simNodes.map((sim) => {
            const meta = nodeMap.get(sim.id);
            if (!meta) return null;
            const selected = selectedId === sim.id;
            return (
              <g
                key={sim.id}
                transform={`translate(${sim.x} ${sim.y})`}
                className={selected ? "bubble selected" : "bubble"}
              >
                <circle r={sim.r} fill={nodeFill(meta)} />
                <text className="bubble-pct" textAnchor="middle" dy="0.35em">
                  {meta.pct >= 3 ? formatPct(meta.pct, 0) : ""}
                </text>
                {meta.role === "infra" && meta.label ? (
                  <text className="bubble-label" textAnchor="middle" y={sim.r + 12}>
                    {meta.label.name}
                  </text>
                ) : null}
                <title>
                  {shortenAddress(meta.address, 4)} · {formatPct(meta.pct)} ·{" "}
                  {meta.role === "cluster"
                    ? `Linked cluster ${meta.clusterIndex! + 1}`
                    : meta.label?.name || "Top holder"}
                </title>
              </g>
            );
          })}
        </g>
      </svg>
      <ul className="legend">
        <li>
          <span className="swatch cluster" /> Linked insider cluster
        </li>
        <li>
          <span className="swatch infra" /> Pool / locker / exchange
        </li>
        <li>
          <span className="swatch regular" /> Regular top holder
        </li>
      </ul>
    </div>
  );
}
