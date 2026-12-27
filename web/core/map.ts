// Map drawing: Google Maps when a browser key is set, otherwise a schematic SVG.
import { safeColor, safeLink } from './protocol.js';

export type Layers = Record<string, any[]>;
export interface Shape {
  d: string; fill: string; opacity: number; stroke: string; width: number; label: string; link: string | null;
}

const rings = (g: any): number[][][] => (g.type === 'MultiPolygon' ? g.coordinates.flat() : g.coordinates);
const points = (g: any): number[][] =>
  g.type === 'Point' ? [g.coordinates] : g.type === 'LineString' ? g.coordinates : rings(g).flat();

export function project(layers: Layers, width = 600, height = 360, pad = 24): Shape[] {
  const features = Object.values(layers).flat();
  const all = features.flatMap(f => points(f.geometry));
  if (!all.length) return [];
  const lats = all.map(p => p[1]);
  const k = Math.cos((((Math.min(...lats) + Math.max(...lats)) / 2) * Math.PI) / 180);
  const xs = all.map(p => p[0] * k);
  const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...lats), Math.max(...lats)];
  const scale = Math.min((width - 2 * pad) / (maxX - minX || 1e-6), (height - 2 * pad) / (maxY - minY || 1e-6));
  const ox = (width - (maxX - minX) * scale) / 2, oy = (height - (maxY - minY) * scale) / 2;
  const xy = ([lng, lat]: number[]) =>
    `${(ox + (lng * k - minX) * scale).toFixed(1)},${(oy + (maxY - lat) * scale).toFixed(1)}`;
  return features.map(f => {
    const g = f.geometry, p = f.properties ?? {};
    const color = safeColor(p.color);
    const base = { label: String(p.label ?? ''), link: safeLink(p.link), fill: color, stroke: color };
    if (g.type === 'Point') {
      const [x, y] = xy(g.coordinates).split(',').map(Number);
      return { ...base, d: `M${x - 6},${y}a6,6 0 1,0 12,0a6,6 0 1,0 -12,0`, opacity: 1, width: 1 };
    }
    if (g.type === 'LineString') {
      return { ...base, d: 'M' + g.coordinates.map(xy).join('L'), fill: 'none', opacity: 1, width: 6 };
    }
    return { ...base, d: rings(g).map((ring: number[][]) => 'M' + ring.map(xy).join('L') + 'Z').join(''),
      opacity: 0.15 + 0.7 * (Number(p.intensity) || 0), width: 1 };
  });
}

let loading: Promise<any> | null = null;
export function loadGoogleMaps(key: string): Promise<any> {
  const w = window as any;
  return (loading ??= new Promise((ok, fail) => {
    w.__geoMapsReady = () => ok(w.google);
    const script = document.createElement('script');
    script.src = `https://maps.googleapis.com/maps/api/js?callback=__geoMapsReady&key=${encodeURIComponent(key)}`;
    script.onerror = () => { loading = null; fail(new Error('Google Maps did not load')); };
    document.head.append(script);
  }));
}

export function drawGoogleMap(google: any, element: HTMLElement, layers: Layers): void {
  const map = new google.maps.Map(element, { zoom: 13, center: { lat: 51.5155, lng: -0.0922 } });
  const bounds = new google.maps.LatLngBounds();
  map.data.addGeoJson({ type: 'FeatureCollection', features: structuredClone(Object.values(layers).flat()) });
  map.data.setStyle((f: any) => ({
    fillColor: safeColor(f.getProperty('color')), fillOpacity: 0.1 + 0.6 * (f.getProperty('intensity') || 0),
    strokeColor: safeColor(f.getProperty('color')), strokeWeight: f.getProperty('color') ? 6 : 1,
    title: String(f.getProperty('label') ?? ''),
  }));
  map.data.forEach((f: any) => f.getGeometry().forEachLatLng((p: any) => bounds.extend(p)));
  if (layers.businesses?.length === 1) {
    map.setCenter(bounds.getCenter());
    map.setZoom(16);
  } else if (!bounds.isEmpty()) map.fitBounds(bounds);
}
