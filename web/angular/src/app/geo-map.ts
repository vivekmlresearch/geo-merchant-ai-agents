import { Component, ElementRef, computed, effect, input, signal, viewChild } from '@angular/core';
import { drawGoogleMap, loadGoogleMaps, project, type Layers } from '../../../core/map';

@Component({
  selector: 'geo-map',
  template: `
    <div class="map">
      @if (google()) {
        <div #target class="gmap"></div>
      } @else {
        <svg viewBox="0 0 600 360" role="img" aria-label="Schematic map of the results">
          @for (s of shapes(); track $index) {
            <path [attr.d]="s.d" [attr.fill]="s.fill" [attr.fill-opacity]="s.opacity" [attr.stroke]="s.stroke"
                  [attr.stroke-width]="s.width" stroke-linecap="round"><title>{{ s.label }}</title></path>
          }
        </svg>
      }
    </div>`,
})
export class GeoMap {
  readonly layers = input.required<Layers>();
  readonly mapsKey = input('');
  protected readonly shapes = computed(() => project(this.layers()));
  protected readonly google = signal<any>(null);
  private readonly target = viewChild<ElementRef<HTMLElement>>('target');

  constructor() {
    effect(() => {
      const key = this.mapsKey();
      if (key) loadGoogleMaps(key).then(g => this.google.set(g)).catch(() => this.google.set(null));
    });
    effect(() => {
      const element = this.target()?.nativeElement;
      if (element) drawGoogleMap(this.google(), element, this.layers());
    });
  }
}
