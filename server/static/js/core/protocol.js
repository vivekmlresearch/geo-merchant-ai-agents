export class SseParser {
    buffer = '';
    push(chunk) {
        this.buffer += chunk;
        const blocks = this.buffer.split(/\r?\n\r?\n/);
        this.buffer = blocks.pop() ?? '';
        const events = [];
        for (const block of blocks) {
            const data = block.split(/\r?\n/).filter(l => l.startsWith('data:'))
                .map(l => l.slice(5).trimStart()).join('\n');
            if (data)
                events.push(JSON.parse(data));
        }
        return events;
    }
}
export async function runAgent(question, options, onEvent, signal) {
    const runId = `run-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
    const response = await fetch(options.url ?? '/v1/agui', {
        method: 'POST', signal,
        headers: {
            'Content-Type': 'application/json', Accept: 'text/event-stream',
            ...(options.token ? { Authorization: `Bearer ${options.token}` } : {}),
            ...(options.appCheck ? { 'X-Firebase-AppCheck': options.appCheck } : {}),
        },
        body: JSON.stringify({
            threadId: options.threadId, runId, state: {}, tools: [], context: [],
            messages: [{ id: `${runId}-u`, role: 'user', content: question }],
            forwardedProps: options.sessionId ? { sessionId: options.sessionId } : {},
        }),
    });
    const traceId = response.headers.get('x-trace-id');
    if (traceId)
        onEvent({ type: 'CUSTOM', name: 'geo.trace', value: { traceId } });
    if (!response.ok || !response.body) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail ?? `Request failed (${response.status})`);
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    const parser = new SseParser();
    let finished = false;
    for (;;) {
        const { done, value } = await reader.read();
        if (done)
            break;
        for (const event of parser.push(decoder.decode(value, { stream: true }))) {
            finished ||= event.type === 'RUN_FINISHED' || event.type === 'RUN_ERROR';
            onEvent(event);
        }
    }
    if (!finished)
        throw new Error('The connection closed before the answer was complete.');
}
const unsafeKey = (key) => key === '__proto__' || key === 'constructor' || key === 'prototype';
const segments = (pointer) => pointer.split('/').slice(1).map(s => s.replace(/~1/g, '/').replace(/~0/g, '~'));
export function getPointer(data, pointer) {
    return segments(pointer).reduce((node, key) => (node != null && Object.prototype.hasOwnProperty.call(node, key) ? node[key] : undefined), data);
}
export function setPointer(data, pointer, value) {
    const keys = segments(pointer);
    if (!keys.length)
        return value ?? {};
    if (keys.some(unsafeKey))
        return data;
    let node = data;
    for (const key of keys.slice(0, -1))
        node = node[key] ??= {};
    const last = keys[keys.length - 1];
    if (value === null || value === undefined)
        delete node[last];
    else
        node[last] = value;
    return data;
}
/** Resolves a literal or {"@path": "/x"} binding. Function calls are not supported. */
export function resolve(surface, value) {
    if (value && typeof value === 'object' && typeof value['@path'] === 'string') {
        return getPointer(surface.data, value['@path']);
    }
    return value;
}
export function applyOperations(surfaces, operations) {
    for (const message of operations) {
        if (message.version !== '1.0')
            throw new Error(`Unsupported A2UI version: ${message.version}`);
        if (message.createSurface) {
            const s = message.createSurface;
            surfaces.set(s.surfaceId, {
                id: s.surfaceId, catalogId: s.catalogId ?? '', data: structuredClone(s.dataModel ?? {}),
                components: new Map((s.components ?? []).map((c) => [c.id, c])),
            });
        }
        else if (message.updateComponents) {
            const surface = surfaces.get(message.updateComponents.surfaceId);
            for (const c of message.updateComponents.components)
                surface?.components.set(c.id, c);
        }
        else if (message.updateDataModel) {
            const { surfaceId, path = '/', value } = message.updateDataModel;
            const surface = surfaces.get(surfaceId);
            if (surface)
                surface.data = setPointer(surface.data, path === '/' ? '' : path, value);
        }
        else if (message.deleteSurface) {
            surfaces.delete(message.deleteSurface.surfaceId);
        }
    }
    return surfaces;
}
export const safeLink = (url) => typeof url === 'string' && url.startsWith('https://') ? url : null;
export const safeColor = (color) => typeof color === 'string' && /^#[0-9a-f]{6}$/i.test(color) ? color : '#4c8df6';
