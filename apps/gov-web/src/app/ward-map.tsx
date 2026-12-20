"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { Map as MapLibreMap } from "maplibre-gl";
import type { FeatureCollection, MultiPolygon, Polygon } from "geojson";
import "maplibre-gl/dist/maplibre-gl.css";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8001";
const directoryUrl = API_URL + "/api/v1/jurisdictions/wards";
const boundaryUrl = API_URL + "/api/v1/jurisdictions/boundaries";
const cityBounds: [[number, number], [number, number]] = [
  [77.34, 12.77],
  [77.86, 13.21],
];

type Ward = {
  ward_id: number;
  ward_number: number;
  name_en: string;
  name_kn: string;
  corporation_code: string;
  corporation_name_en: string;
  bbox: { min_lon: number; min_lat: number; max_lon: number; max_lat: number };
};
type Boundary = { Corporation: string; ward_id: string };
type LayerMode = "corporation" | "uniform";

const CORP_META = [
  { code: "NORTH", label: "North", token: "--corp-north" },
  { code: "SOUTH", label: "South", token: "--corp-south" },
  { code: "EAST", label: "East", token: "--corp-east" },
  { code: "WEST", label: "West", token: "--corp-west" },
  { code: "CENTRAL", label: "Central", token: "--corp-central" },
] as const;

const AGENCY_GUIDE = [
  {
    agency: "GBA / 5 City Corporations",
    scope: "Roads, potholes, garbage, streetlights, parks",
    helpline: "1533",
  },
  { agency: "BWSSB", scope: "Water supply leaks, sewage & underground drains", helpline: "1916" },
  { agency: "BESCOM", scope: "Live wires, transformers & power outages", helpline: "1912" },
  { agency: "KSPCB", scope: "Air, noise & industrial pollution", helpline: "080-25589112" },
] as const;

const wardKey = (ward: Ward) => ward.corporation_code + ":" + ward.ward_number;

function buildFillColorExpression(mode: LayerMode, getToken: (name: string) => string): unknown {
  if (mode === "uniform") return getToken("--green");
  return [
    "match",
    ["get", "corp"],
    "NORTH",
    getToken("--corp-north"),
    "SOUTH",
    getToken("--corp-south"),
    "EAST",
    getToken("--corp-east"),
    "WEST",
    getToken("--corp-west"),
    "CENTRAL",
    getToken("--corp-central"),
    getToken("--green"),
  ];
}

export default function WardMap() {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | undefined>(undefined);
  const modeRef = useRef<LayerMode>("corporation");

  const [directory, setDirectory] = useState<Ward[]>([]);
  const [directoryStatus, setDirectoryStatus] = useState("loading");
  const [mapStatus, setMapStatus] = useState("loading");
  const [attempt, setAttempt] = useState(0);
  const [corporation, setCorporation] = useState("");
  const [query, setQuery] = useState("");
  const [selectedKey, setSelected] = useState("");
  const [hoveredKey, setHoveredKey] = useState("");
  const [layerMode, setLayerMode] = useState<LayerMode>("corporation");
  const [hint, setHint] = useState("");
  const [limit, setLimit] = useState(14);
  const [assistantOpen, setAssistantOpen] = useState(false);

  modeRef.current = layerMode;

  const byKey = useMemo(() => new Map(directory.map((ward) => [wardKey(ward), ward])), [directory]);

  const matches = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase();
    return directory.filter(
      (ward) =>
        (!corporation || ward.corporation_code === corporation) &&
        (!needle ||
          [ward.name_en, ward.name_kn, String(ward.ward_number), ward.corporation_name_en].some(
            (value) => value.toLocaleLowerCase().includes(needle),
          )),
    );
  }, [directory, query, corporation]);

  const selected = byKey.get(selectedKey);
  const hovered = hoveredKey && hoveredKey !== selectedKey ? byKey.get(hoveredKey) : undefined;

  const corpCounts = useMemo(() => {
    const counts = new Map<string, { code: string; name: string; count: number }>();
    for (const ward of directory) {
      const entry = counts.get(ward.corporation_code);
      if (entry) entry.count += 1;
      else
        counts.set(ward.corporation_code, {
          code: ward.corporation_code,
          name: ward.corporation_name_en,
          count: 1,
        });
    }
    return [...counts.values()].sort((a, b) => b.count - a.count);
  }, [directory]);

  const maxCorpCount = Math.max(1, ...corpCounts.map((c) => c.count));

  useEffect(() => {
    const controller = new AbortController();
    let map: MapLibreMap | undefined;
    let theme: MutationObserver | undefined;
    const signal = controller.signal;

    fetch(directoryUrl + "?limit=500", { signal })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const { items } = (await response.json()) as { items: Ward[] };
        if (signal.aborted) return;
        setDirectory(items);
        setDirectoryStatus("ready");
      })
      .catch(() => {
        if (!signal.aborted) setDirectoryStatus("error");
      });

    Promise.all([
      import("maplibre-gl"),
      fetch(boundaryUrl, { signal }).then(async (response) => {
        if (!response.ok) throw new Error();
        return (await response.json()) as FeatureCollection<Polygon | MultiPolygon, Boundary>;
      }),
    ])
      .then(([{ Map, NavigationControl }, boundaries]) => {
        if (signal.aborted || !container.current) return;
        const source = {
          ...boundaries,
          features: boundaries.features.map((feature) => {
            const corp = feature.properties.Corporation.toUpperCase();
            return {
              ...feature,
              properties: {
                ...feature.properties,
                corp,
                key: corp + ":" + Number(feature.properties.ward_id),
              },
            };
          }),
        };
        const color = (token: string) =>
          getComputedStyle(document.documentElement).getPropertyValue(token).trim();

        map = new Map({
          container: container.current,
          bounds: cityBounds,
          fitBoundsOptions: { padding: 24, duration: 0 },
          maxBounds: [
            [77.2, 12.58],
            [78, 13.4],
          ],
          dragRotate: false,
          pitchWithRotate: false,
          touchPitch: false,
          scrollZoom: false,
          style: {
            version: 8,
            sources: {
              wards: { type: "geojson", data: source, attribution: "OpenCity / Bharatlas (CC0)" },
            },
            layers: [
              {
                id: "paper",
                type: "background",
                paint: { "background-color": color("--surface-2") },
              },
              {
                id: "wards",
                type: "fill",
                source: "wards",
                paint: {
                  "fill-color": buildFillColorExpression(modeRef.current, color) as never,
                  "fill-opacity": 0.44,
                },
              },
              {
                id: "outline",
                type: "line",
                source: "wards",
                paint: { "line-color": color("--surface"), "line-width": 0.9 },
              },
              {
                id: "hover-fill",
                type: "fill",
                source: "wards",
                filter: ["==", ["get", "key"], ""],
                paint: { "fill-color": color("--lime"), "fill-opacity": 0.42 },
              },
              {
                id: "selected",
                type: "fill",
                source: "wards",
                filter: ["==", ["get", "key"], ""],
                paint: { "fill-color": color("--lime"), "fill-opacity": 0.9 },
              },
              {
                id: "selected-line",
                type: "line",
                source: "wards",
                filter: ["==", ["get", "key"], ""],
                paint: { "line-color": color("--ink"), "line-width": 2.2 },
              },
            ],
          },
        });
        mapRef.current = map;
        map.addControl(new NavigationControl({ showCompass: false }), "top-right");
        map.on("load", () => setMapStatus("ready"));
        map.on("error", () => {
          if (!map?.loaded()) setMapStatus("error");
        });
        map.on("click", "wards", (event) => {
          const keys = [
            ...new Set(event.features?.map((feature) => String(feature.properties.key))),
          ];
          setHint(
            keys.length > 1
              ? "Multiple boundaries meet here. Pick the ward from the directory."
              : "",
          );
          if (keys.length === 1) setSelected(keys[0] ?? "");
        });
        map.on("mousemove", "wards", (event) => {
          if (!map) return;
          map.getCanvas().style.cursor = "pointer";
          const key = String(event.features?.[0]?.properties?.key || "");
          setHoveredKey(key);
        });
        map.on("mouseleave", "wards", () => {
          if (map) map.getCanvas().style.cursor = "";
          setHoveredKey("");
        });

        theme = new MutationObserver(() => {
          if (!map?.isStyleLoaded()) return;
          map.setPaintProperty("paper", "background-color", color("--surface-2"));
          map.setPaintProperty(
            "wards",
            "fill-color",
            buildFillColorExpression(modeRef.current, color) as never,
          );
          map.setPaintProperty("outline", "line-color", color("--surface"));
          map.setPaintProperty("hover-fill", "fill-color", color("--lime"));
          map.setPaintProperty("selected", "fill-color", color("--lime"));
          map.setPaintProperty("selected-line", "line-color", color("--ink"));
        });
        theme.observe(document.documentElement, { attributeFilter: ["data-theme"] });
      })
      .catch(() => {
        if (!signal.aborted) setMapStatus("error");
      });

    return () => {
      controller.abort();
      theme?.disconnect();
      map?.remove();
      mapRef.current = undefined;
    };
  }, [attempt]);

  useEffect(() => {
    const map = mapRef.current;
    if (mapStatus !== "ready" || !map || !map.isStyleLoaded()) return;
    const color = (token: string) =>
      getComputedStyle(document.documentElement).getPropertyValue(token).trim();
    map.setPaintProperty(
      "wards",
      "fill-color",
      buildFillColorExpression(layerMode, color) as never,
    );
  }, [layerMode, mapStatus]);

  useEffect(() => {
    const map = mapRef.current;
    if (mapStatus !== "ready" || !map) return;
    const filter =
      corporation || query.trim()
        ? (["in", ["get", "key"], ["literal", matches.map(wardKey)]] as [
            "in",
            ["get", string],
            ["literal", string[]],
          ])
        : null;
    for (const layer of ["wards", "outline"]) map.setFilter(layer, filter);
    const active = selected ? wardKey(selected) : "";
    for (const layer of ["selected", "selected-line"])
      map.setFilter(layer, ["==", ["get", "key"], active]);
    map.setFilter("hover-fill", ["==", ["get", "key"], hoveredKey || ""]);
  }, [mapStatus, matches, query, corporation, selected, hoveredKey]);

  function focusWard(ward: Ward) {
    setSelected(wardKey(ward));
    setHint("");
    const { min_lon, min_lat, max_lon, max_lat } = ward.bbox;
    mapRef.current?.fitBounds(
      [
        [min_lon, min_lat],
        [max_lon, max_lat],
      ],
      { padding: 36, maxZoom: 15, duration: 0 },
    );
  }

  function focusCorporation(corpCode: string) {
    setCorporation(corpCode);
    setLimit(14);
    setHint("");
    if (!corpCode) {
      mapRef.current?.fitBounds(cityBounds, { padding: 24, duration: 0 });
      return;
    }
    const corpWards = directory.filter((w) => w.corporation_code === corpCode);
    if (!corpWards.length) return;
    const minLon = Math.min(...corpWards.map((w) => w.bbox.min_lon));
    const minLat = Math.min(...corpWards.map((w) => w.bbox.min_lat));
    const maxLon = Math.max(...corpWards.map((w) => w.bbox.max_lon));
    const maxLat = Math.max(...corpWards.map((w) => w.bbox.max_lat));
    mapRef.current?.fitBounds(
      [
        [minLon, minLat],
        [maxLon, maxLat],
      ],
      { padding: 28, duration: 0 },
    );
  }

  return (
    <section aria-label="Bengaluru city intelligence ward explorer" className="ward-workspace">
      <div className="ward-stage">
        <div
          ref={container}
          aria-label="Interactive Bengaluru 369-ward map"
          className="cp-ward-map"
        />

        <div className="ward-toolbar" role="toolbar" aria-label="Map view controls">
          <button
            type="button"
            disabled={mapStatus !== "ready"}
            aria-pressed={layerMode === "corporation"}
            onClick={() =>
              setLayerMode((prev) => (prev === "corporation" ? "uniform" : "corporation"))
            }
          >
            {layerMode === "corporation" ? "Layer: Corporations" : "Layer: Uniform"}
          </button>
          <button
            type="button"
            disabled={mapStatus !== "ready"}
            onClick={() => {
              mapRef.current?.fitBounds(cityBounds, { padding: 24, duration: 0 });
              setCorporation("");
              setSelected("");
              setQuery("");
              setHint("");
            }}
          >
            Reset view
          </button>
        </div>

        {hovered && (
          <div className="ward-hover-card" role="status" aria-live="polite">
            <strong>
              Ward {hovered.ward_number} · {hovered.name_en}
            </strong>
            <span lang="kn">{hovered.name_kn}</span>
            <small>{hovered.corporation_name_en}</small>
          </div>
        )}

        {mapStatus !== "ready" && (
          <p className="ward-map-notice" role="status">
            {mapStatus === "loading"
              ? "Loading 369 verified Bengaluru ward boundaries…"
              : "Map canvas unavailable. Use the searchable ward directory on the right."}
          </p>
        )}

        <div className="ward-legend" aria-label="Map legend">
          {layerMode === "corporation" ? (
            CORP_META.map((c) => (
              <span key={c.code} className="ward-legend-item">
                <span className={`ward-swatch corp-${c.code.toLowerCase()}`} />
                {c.label}
              </span>
            ))
          ) : (
            <span className="ward-legend-item">
              <span className="ward-swatch" />
              Ward boundary
            </span>
          )}
          <span className="ward-legend-item">
            <span className="ward-swatch selected" />
            Selected
          </span>
        </div>
      </div>

      <aside className="ward-panel" aria-label="Ward filters and intelligence directory">
        <div className="ward-panel-head">
          <h2>Ward intelligence</h2>
          <span className="ward-count-pill">
            {directoryStatus === "ready" ? `${matches.length} / ${directory.length}` : "…"}
          </span>
        </div>

        {corpCounts.length > 0 && (
          <div className="ward-corp-bars" aria-label="Official ward count by city corporation">
            {corpCounts.map((c) => (
              <button
                key={c.code}
                type="button"
                className="ward-corp-bar-btn"
                aria-pressed={corporation === c.code}
                onClick={() => focusCorporation(corporation === c.code ? "" : c.code)}
              >
                <span className="ward-corp-bar-label">
                  <span className={`ward-swatch corp-${c.code.toLowerCase()}`} />
                  {c.code.charAt(0) + c.code.slice(1).toLowerCase()}
                </span>
                <span className="ward-corp-track" aria-hidden="true">
                  <span
                    className={`ward-corp-fill corp-${c.code.toLowerCase()}`}
                    style={{ width: `${Math.round((c.count / maxCorpCount) * 100)}%` }}
                  />
                </span>
                <strong>{c.count}</strong>
              </button>
            ))}
          </div>
        )}

        <div className="ward-filter-grid">
          <label htmlFor="ward-corporation">
            Corporation
            <select
              id="ward-corporation"
              value={corporation}
              onChange={(event) => focusCorporation(event.target.value)}
            >
              <option value="">All 5 corporations</option>
              {corpCounts.map((c) => (
                <option key={c.code} value={c.code}>
                  {c.name} ({c.count})
                </option>
              ))}
            </select>
          </label>
          <label htmlFor="ward-search-input">
            Search English or ಕನ್ನಡ
            <input
              id="ward-search-input"
              type="search"
              value={query}
              placeholder="Ward name or number…"
              onChange={(event) => {
                setQuery(event.target.value);
                setLimit(14);
                setHint("");
              }}
            />
          </label>
        </div>

        {(directoryStatus === "error" || mapStatus === "error") && (
          <button
            type="button"
            className="ward-retry-btn"
            onClick={() => {
              setMapStatus("loading");
              setDirectoryStatus("loading");
              setAttempt((previous) => previous + 1);
            }}
          >
            Retry loading boundaries
          </button>
        )}

        <div className="ward-result-status" role="status">
          {hint ||
            (selected && `Selected Ward ${selected.ward_number} · ${selected.name_en}`) ||
            (directoryStatus === "ready"
              ? `Showing ${Math.min(limit, matches.length)} of ${matches.length} matching wards`
              : directoryStatus === "loading"
                ? "Loading Bengaluru ward directory…"
                : "Ward directory unavailable.")}
        </div>

        {selected && (
          <div className="ward-selection">
            <div className="ward-selection-top">
              <strong>
                Ward {selected.ward_number}: {selected.name_en}
              </strong>
              <button
                type="button"
                className="ward-clear-sel"
                aria-label="Clear selected ward"
                onClick={() => setSelected("")}
              >
                Clear
              </button>
            </div>
            <span lang="kn">{selected.name_kn}</span>
            <small>{selected.corporation_name_en}</small>
            <small className="ward-bbox">
              Bounds: {selected.bbox.min_lat.toFixed(4)}°N – {selected.bbox.max_lat.toFixed(4)}°N,{" "}
              {selected.bbox.min_lon.toFixed(4)}°E – {selected.bbox.max_lon.toFixed(4)}°E
            </small>
          </div>
        )}

        {directoryStatus === "ready" && !matches.length && (
          <p className="ward-empty">No wards match your filter. Try a different name or reset.</p>
        )}

        <div className="ward-results">
          {matches.slice(0, limit).map((ward) => (
            <button
              type="button"
              key={ward.ward_id}
              aria-pressed={selectedKey === wardKey(ward)}
              onClick={() => focusWard(ward)}
            >
              <span className="ward-num">{ward.ward_number}</span>
              <span className="ward-meta">
                <strong>{ward.name_en}</strong>
                <small lang="kn">{ward.name_kn}</small>
              </span>
              <span className={`ward-corp-tag corp-${ward.corporation_code.toLowerCase()}`}>
                {ward.corporation_code}
              </span>
            </button>
          ))}
          {matches.length > limit && (
            <button
              type="button"
              className="ward-more-btn"
              onClick={() => setLimit((previous) => previous + 20)}
            >
              Show more wards ({matches.length - limit} remaining)
            </button>
          )}
        </div>

        <div className="ward-assistant-box">
          <button
            type="button"
            className="ward-assistant-toggle"
            aria-expanded={assistantOpen}
            onClick={() => setAssistantOpen((prev) => !prev)}
          >
            <span>Routing &amp; agency reference</span>
            <span>{assistantOpen ? "Hide" : "Show"}</span>
          </button>
          {assistantOpen && (
            <div className="ward-assistant-content">
              <p>
                Verified Bengaluru agency jurisdiction guide (advisory reference for municipal
                staff):
              </p>
              <ul>
                {AGENCY_GUIDE.map((item) => (
                  <li key={item.agency}>
                    <strong>
                      {item.agency} ({item.helpline})
                    </strong>
                    <span>{item.scope}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </aside>

      <footer className="ward-sources">
        <a href={directoryUrl}>Ward directory JSON</a>
        <a href={API_URL + "/api/v1/jurisdictions/provenance"}>
          Verified boundary provenance &amp; CC0 license
        </a>
        <a href="https://t.me/CivicHelpBengaluruBot" target="_blank" rel="noopener noreferrer">
          CivicHelp Telegram Bot (@CivicHelpBengaluruBot)
        </a>
      </footer>
    </section>
  );
}
