/** Mono samples in [-1, 1] to a 16-bit WAV file, downsampled to about 16 kHz. */
export function encodeWav(samples, rate) {
    const step = Math.max(1, Math.floor(rate / 16000));
    const count = Math.floor(samples.length / step);
    const out = new DataView(new ArrayBuffer(44 + count * 2));
    const text = (at, value) => [...value].forEach((c, i) => out.setUint8(at + i, c.charCodeAt(0)));
    text(0, 'RIFF');
    out.setUint32(4, 36 + count * 2, true);
    text(8, 'WAVEfmt ');
    out.setUint32(16, 16, true);
    out.setUint16(20, 1, true);
    out.setUint16(22, 1, true);
    out.setUint32(24, rate / step, true);
    out.setUint32(28, (rate / step) * 2, true);
    out.setUint16(32, 2, true);
    out.setUint16(34, 16, true);
    text(36, 'data');
    out.setUint32(40, count * 2, true);
    for (let i = 0; i < count; i++) {
        out.setInt16(44 + i * 2, Math.max(-1, Math.min(1, samples[i * step])) * 0x7fff, true);
    }
    return out.buffer;
}
