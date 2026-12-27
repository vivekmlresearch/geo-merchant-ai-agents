import { Injectable, signal } from '@angular/core';

@Injectable({ providedIn: 'root' })
export class MapsKey {
  readonly key = signal('');
  constructor() {
    fetch('/config').then(r => r.json()).then(c => this.key.set(c.maps_key)).catch(() => {});
  }
}
