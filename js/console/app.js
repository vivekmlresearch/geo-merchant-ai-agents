// Zero-build console: draws A2UI surfaces from the geo catalog with plain DOM.
import { applyOperations, resolve, runAgent, safeColor } from '../core/protocol.js';
import { drawGoogleMap, loadGoogleMaps, project } from '../core/map.js';
import { encodeWav } from '../core/wav.js';
const $ = (id) => document.getElementById(id);
const surfaces = new Map();
const threadId = `thread-${Date.now().toString(36)}`;
let sessionId;
let mapsKey = '';
let running = null;
function el(tag, cls = '', text = '') {
    const node = document.createElement(tag);
    if (cls)
        node.className = cls;
    if (text)
        node.textContent = text;
    return node;
}
function schematic(box, layers) {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 600 360');
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', 'Schematic map of the results');
    for (const shape of project(layers)) {
        const path = document.createElementNS(ns, 'path');
        const attrs = { d: shape.d, fill: shape.fill, 'fill-opacity': shape.opacity, stroke: shape.stroke,
            'stroke-width': shape.width, 'stroke-linecap': 'round' };
        for (const [k, v] of Object.entries(attrs))
            path.setAttribute(k, String(v));
        const title = document.createElementNS(ns, 'title');
        title.textContent = shape.label;
        path.append(title);
        if (shape.link) {
            const a = document.createElementNS(ns, 'a');
            a.setAttribute('href', shape.link);
            a.setAttribute('target', '_blank');
            a.append(path);
            svg.append(a);
        }
        else
            svg.append(path);
    }
    box.replaceChildren(svg);
}
function render(surface, id, seen = new Set()) {
    const c = surface.components.get(id);
    if (!c || seen.has(id))
        return document.createTextNode('');
    const inside = new Set(seen).add(id);
    const value = (v) => resolve(surface, v);
    switch (c.component) {
        case 'Column':
        case 'Row': {
            const box = el('div', c.component.toLowerCase());
            box.dataset.id = c.id;
            box.append(...c.children.map((child) => render(surface, child, inside)));
            return box;
        }
        case 'Text':
            return el('p', `text ${c.variant ?? 'body'}`, String(value(c.text) ?? ''));
        case 'Button': {
            const button = el('button', 'chip');
            button.type = 'button';
            button.append(render(surface, c.child, inside));
            button.onclick = () => {
                const event = c.action?.event;
                if (event?.name === 'ask')
                    ask(String(value(event.context.question)));
            };
            return button;
        }
        case 'StatTile': {
            const tile = el('div', 'stat');
            tile.append(el('strong', '', String(value(c.value) ?? '-')), el('span', '', c.label));
            return tile;
        }
        case 'BarList': {
            const box = el('section', 'bars');
            const items = value(c.items) ?? [];
            const max = Math.max(...items.map(i => i.value), 1e-9);
            box.append(el('h3', '', c.title));
            for (const item of items) {
                const bar = el('div', 'bar');
                bar.style.width = `${Math.max(4, (item.value / max) * 100)}%`;
                bar.style.background = safeColor(item.color);
                const row = el('div', 'barrow');
                const track = el('div', 'track');
                track.append(bar);
                row.append(el('span', '', item.label), track, el('b', '', String(item.value)));
                box.append(row);
            }
            return box;
        }
        case 'GeoMap': {
            const box = el('div', 'map');
            const layers = value(c.layers) ?? {};
            if (layers.businesses) {
                const panel = el('section', 'column');
                const list = el('ol', 'business-list');
                for (const { properties: p, geometry } of layers.businesses) {
                    const item = el('li');
                    const [lng, lat] = geometry.coordinates;
                    const maps = el('a', '', p.label);
                    maps.href = 'https://www.google.com/maps/search/?api=1&query=' +
                        encodeURIComponent(lat + ',' + lng) + '&query_place_id=' + encodeURIComponent(p.place_id);
                    const earth = el('a', '', 'Google Earth 3D');
                    earth.href = 'https://earth.google.com/web/search/' + lat + ',' + lng;
                    for (const link of [maps, earth]) {
                        link.target = '_blank';
                        link.rel = 'noopener noreferrer';
                    }
                    item.append(maps, ' / ', earth, el('p', 'text', p.address));
                    for (const credit of p.credits ?? [])
                        item.append(el('small', '', credit));
                    list.append(item);
                }
                panel.append(box, el('strong', '', 'Google Maps'), list);
                box.textContent = 'Use the listing links to open Google Maps.';
                if (mapsKey)
                    loadGoogleMaps(mapsKey).then(google => {
                        const target = el('div', 'gmap');
                        box.replaceChildren(target);
                        drawGoogleMap(google, target, layers);
                    }).catch(() => { box.textContent = 'Map unavailable. Open a listing below.'; });
                return panel;
            }
            schematic(box, layers);
            if (mapsKey) {
                loadGoogleMaps(mapsKey).then(google => {
                    const target = el('div', 'gmap');
                    box.replaceChildren(target);
                    drawGoogleMap(google, target, layers);
                }).catch(() => { });
            }
            return box;
        }
        case 'TraceList': {
            const box = el('details', 'trace');
            box.append(el('summary', '', 'How was this answer made?'));
            const list = el('ol');
            for (const step of value(c.steps) ?? []) {
                const item = el('li');
                item.append(el('strong', '', step.title), el('p', '', step.why), el('small', '', `${step.tech} · ${step.ms < 1 ? 'under 1' : step.ms} ms`));
                list.append(item);
            }
            box.append(list);
            return box;
        }
        default:
            return el('p', 'text caption', `Unsupported component: ${c.component}`);
    }
}
async function ask(question) {
    running?.abort();
    running = new AbortController();
    const turn = el('article', 'turn');
    const status = el('div', 'status');
    status.setAttribute('aria-live', 'polite');
    turn.append(el('h2', '', question), status);
    $('feed').prepend(turn);
    $('welcome').hidden = true;
    const progress = new Map();
    try {
        const token = await window.getIdToken?.();
        await runAgent(question, { threadId, sessionId, token, appCheck: await window.getAppCheckToken?.() }, event => {
            if (event.type === 'CUSTOM' && event.name === 'geo.trace') {
                const trace = el('a', 'pill', 'View agent trace');
                trace.href = '/geo-merchant-ai-agents/activity.html#' + encodeURIComponent(event.value.traceId);
                trace.style.color = '#b8d5ff';
                status.append(trace);
            }
            else if (event.type === 'STEP_STARTED') {
                const pill = el('span', 'pill busy', event.stepName);
                progress.set(event.stepName, pill);
                status.append(pill);
            }
            else if (event.type === 'STEP_FINISHED') {
                progress.get(event.stepName)?.classList.remove('busy');
            }
            else if (event.type === 'CUSTOM' && event.name === 'geo.session') {
                sessionId = event.value.sessionId;
            }
            else if (event.type === 'ACTIVITY_SNAPSHOT' && event.activityType === 'a2ui-surface') {
                const operations = event.content.a2ui_operations;
                applyOperations(surfaces, operations);
                const surface = surfaces.get(operations[0].createSurface.surfaceId);
                turn.append(render(surface, 'root'));
            }
            else if (event.type === 'RUN_ERROR') {
                turn.append(el('p', 'error', event.message));
            }
        }, running.signal);
    }
    catch (error) {
        turn.append(el('p', 'error', error.name === 'AbortError' ? 'Stopped.' : error.message));
    }
    status.querySelectorAll('.busy').forEach(p => p.classList.remove('busy'));
}
$('form').addEventListener('submit', event => {
    event.preventDefault();
    const input = $('question');
    if (input.value.trim().length >= 3)
        ask(input.value.trim());
    input.value = '';
});
document.querySelectorAll('[data-ask]').forEach(b => (b.onclick = () => ask(b.dataset.ask)));
$('about-open').onclick = () => $('about').showModal();
$('about-close').onclick = () => $('about').close();
const draft = new URLSearchParams(location.hash.slice(1)).get('ask');
if (draft) {
    const field = $('question');
    field.value = draft.slice(0, 500);
    field.focus();
    history.replaceState(null, '', location.pathname);
}
fetch('/config').then(r => r.json()).then(c => {
    mapsKey = c.maps_key;
    if (c.offline) {
        $('availability').textContent = 'Local business guidance. Maps, live data and paid services are off.';
        document.querySelectorAll('[data-ask]').forEach((b,i) => {
      const prompts = ['How can I improve customer retention?', 'Check my pricing and margin', 'When should I reorder stock?'];
      b.hidden = i >= prompts.length;
      if (!b.hidden) b.textContent = b.dataset.ask = prompts[i];
    });
        $('mic').hidden = true;
        $('welcome').querySelector('.hero').textContent = 'Ask your business team.';
        $('welcome').querySelectorAll('p')[1].textContent = 'Try pricing, inventory or delivery decisions. Use the decision lab to compare numbers.';
        $('question').placeholder = 'How should I check pricing and stock?';
    }
    else if (c.live) {
        $('availability').textContent = c.places_configured
            ? 'Try Find bakeries in your city. Include the city and country.'
            : 'Live business search needs a Places server key. Explore cities opens Google Maps and Earth.';
    }
    else {
        $('availability').textContent = 'Preview with synthetic data';
        document.querySelectorAll('[data-ask^="Find cafes"],[data-ask^="Find pharmacies"]').forEach(b => b.hidden = true);
        document.querySelector('[data-ask^="Plan deliveries"]').hidden = false;
    }
}).catch(() => { $('availability').textContent = 'Unable to check service configuration.'; });
fetch('/v1/explain').then(r => r.json()).then(({ tech }) => {
    for (const t of tech) {
        const item = el('li');
        item.append(el('small', '', t.layer), el('strong', '', t.name), el('p', '', t.plain));
        $('tech').append(item);
    }
}).catch(() => { });
// Voice: record, convert to WAV (which the server accepts), transcribe, then ask as usual.
const mic = $('mic');
let recorder = null;
mic.hidden = !navigator.mediaDevices?.getUserMedia;
mic.onclick = async () => {
    if (recorder)
        return recorder.stop();
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true }).catch(() => null);
    if (!stream)
        return;
    const chunks = [];
    const rec = (recorder = new MediaRecorder(stream));
    rec.ondataavailable = e => chunks.push(e.data);
    rec.onstop = async () => {
        stream.getTracks().forEach(t => t.stop());
        recorder = null;
        mic.classList.remove('on');
        const context = new AudioContext();
        const sound = await context.decodeAudioData(await new Blob(chunks).arrayBuffer());
        await context.close();
        const form = new FormData();
        form.append('audio', new Blob([encodeWav(sound.getChannelData(0), sound.sampleRate)], { type: 'audio/wav' }), 'q.wav');
        const token = await window.getIdToken?.();
        const response = await fetch('/v1/transcribe', { method: 'POST', body: form,
            headers: token ? { Authorization: `Bearer ${token}` } : {} });
        const body = await response.json().catch(() => ({}));
        if (response.ok && body.transcript)
            ask(body.transcript);
        else
            alert(body.detail ?? 'Voice needs the full server (not available in preview).');
    };
    rec.start();
    mic.classList.add('on');
};
if (false)
    navigator.serviceWorker.register('/sw.js').catch(() => { });
