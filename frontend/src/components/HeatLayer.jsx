import { useEffect, useRef } from "react";
import L from "leaflet";
import { useMap } from "react-leaflet";
import { RISK } from "../risk";

const EARTH_CIRCUMFERENCE_M = 40075016.686;
const MILE_M = 1609.344;

/**
 * Canvas heat layer. Each corridor sample is drawn as a soft radial blob coloured
 * by its risk level, worst levels on top, so overlaps never make a calm area look
 * dangerous (unlike additive heat-map libraries). Changing the forecast hour only
 * repaints this canvas; React does not re-render the map.
 */
export default function HeatLayer({ points, hour, layer, radiusMiles, visible }) {
  const map = useMap();
  const latest = useRef({});
  const scheduleRef = useRef(null);
  latest.current = { points, hour, layer, radiusMiles, visible };

  useEffect(() => {
    const pane = map.getPane("heat") || map.createPane("heat");
    pane.style.zIndex = 350;
    pane.style.pointerEvents = "none";
    const canvas = L.DomUtil.create("canvas", "heat-canvas");
    canvas.setAttribute("aria-hidden", "true");
    pane.appendChild(canvas);
    let frame = 0;

    const render = () => {
      frame = 0;
      const { points: pts, hour: h, layer: lyr, radiusMiles: rm, visible: show } = latest.current;
      const size = map.getSize();
      const dpr = window.devicePixelRatio || 1;
      if (canvas.width !== Math.round(size.x * dpr) || canvas.height !== Math.round(size.y * dpr)) {
        canvas.width = Math.round(size.x * dpr);
        canvas.height = Math.round(size.y * dpr);
        canvas.style.width = `${size.x}px`;
        canvas.style.height = `${size.y}px`;
      }
      L.DomUtil.setPosition(canvas, map.containerPointToLayerPoint([0, 0]));
      const ctx = canvas.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, size.x, size.y);
      if (!show || !pts || !pts.length) return;

      const zoom = map.getZoom();
      const items = [];
      for (const p of pts) {
        const level = p.levels[lyr]?.[h] ?? 0;
        const c = map.latLngToContainerPoint([p.lat, p.lng]);
        const mpp = (EARTH_CIRCUMFERENCE_M * Math.cos((p.lat * Math.PI) / 180)) / (256 * 2 ** zoom);
        const r = Math.min(150, Math.max(12, (rm * MILE_M) / mpp));
        if (c.x < -r || c.y < -r || c.x > size.x + r || c.y > size.y + r) continue;
        items.push({ x: c.x, y: c.y, r, level });
      }
      items.sort((a, b) => a.level - b.level); // worst drawn last, on top
      for (const it of items) {
        const style = RISK[it.level] ?? RISK[0];
        const g = ctx.createRadialGradient(it.x, it.y, 0, it.x, it.y, it.r);
        g.addColorStop(0, `rgba(${style.heat},${style.alpha})`);
        g.addColorStop(0.6, `rgba(${style.heat},${style.alpha * 0.75})`);
        g.addColorStop(1, `rgba(${style.heat},0)`);
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(it.x, it.y, it.r, 0, Math.PI * 2);
        ctx.fill();
      }
    };

    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(render);
    };
    scheduleRef.current = schedule;
    const hide = () => { canvas.style.visibility = "hidden"; };
    const show = () => { canvas.style.visibility = "visible"; schedule(); };

    map.on("move resize", schedule);
    map.on("zoomstart", hide);
    map.on("zoomend", show);
    schedule();

    return () => {
      if (frame) cancelAnimationFrame(frame);
      map.off("move resize", schedule);
      map.off("zoomstart", hide);
      map.off("zoomend", show);
      scheduleRef.current = null;
      canvas.remove();
    };
  }, [map]);

  useEffect(() => {
    scheduleRef.current?.();
  }, [points, hour, layer, radiusMiles, visible]);

  return null;
}
