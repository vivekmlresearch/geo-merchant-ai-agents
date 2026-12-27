// The geo catalog on Google's official @a2ui/angular renderer: basic Column, Row, Text and
// Button come from A2UI itself; the four geo components are plain Angular components.
import { Component, computed, inject } from '@angular/core';
import { MatExpansionModule } from '@angular/material/expansion';
import { BasicCatalogBase, CatalogComponent, createComponentImplementation } from '@a2ui/angular';
import type { ComponentApi } from '@a2ui/web_core';
import { DynamicValueSchema } from '@a2ui/web_core/v1_0';
import { z } from 'zod';
import { safeColor } from '../../../core/protocol';
import type { Layers } from '../../../core/map';
import { GeoMap } from './geo-map';
import { MapsKey } from './maps-key';

export const CATALOG_ID = 'https://github.com/vivekmlresearch/geo-agents-adk/catalogs/geo/v1/catalog.json';

const StatTileApi = { name: 'StatTile', schema: z.object({ label: z.string(), value: DynamicValueSchema }) } satisfies ComponentApi;
const BarListApi = { name: 'BarList', schema: z.object({ title: z.string(), items: DynamicValueSchema }) } satisfies ComponentApi;
const GeoMapApi = { name: 'GeoMap', schema: z.object({ layers: DynamicValueSchema }) } satisfies ComponentApi;
const TraceListApi = { name: 'TraceList', schema: z.object({ steps: DynamicValueSchema }) } satisfies ComponentApi;

@Component({
  selector: 'geo-stat',
  host: { class: 'stat' },
  template: `<strong>{{ props().value?.value() }}</strong><span>{{ props().label?.value() }}</span>`,
})
class StatTile extends CatalogComponent<typeof StatTileApi> {}

@Component({
  selector: 'geo-bars',
  host: { class: 'bars' },
  template: `
    <h3>{{ props().title?.value() }}</h3>
    @for (item of bars(); track $index) {
      <div class="barrow">
        <span>{{ item.label }}</span>
        <div class="track"><div class="bar" [style.width.%]="item.percent" [style.background]="item.color"></div></div>
        <b>{{ item.value }}</b>
      </div>
    }`,
})
class BarList extends CatalogComponent<typeof BarListApi> {
  protected readonly bars = computed(() => {
    const items = (this.props().items?.value() ?? []) as { label: string; value: number; color?: string }[];
    const max = Math.max(...items.map(i => i.value), 1e-9);
    return items.map(i => ({ ...i, color: safeColor(i.color), percent: Math.max(4, (i.value / max) * 100) }));
  });
}

@Component({
  selector: 'geo-map-node',
  imports: [GeoMap],
  template: `<geo-map [layers]="layers()" [mapsKey]="maps.key()" />`,
})
class GeoMapNode extends CatalogComponent<typeof GeoMapApi> {
  protected readonly maps = inject(MapsKey);
  protected readonly layers = computed(() => (this.props().layers?.value() ?? {}) as Layers);
}

@Component({
  selector: 'geo-trace',
  imports: [MatExpansionModule],
  template: `
    <mat-expansion-panel>
      <mat-expansion-panel-header>How was this answer made?</mat-expansion-panel-header>
      <ol class="trace">
        @for (step of steps(); track $index) {
          <li><strong>{{ step.title }}</strong><p>{{ step.why }}</p>
            <small>{{ step.tech }} · {{ step.ms < 1 ? 'under 1' : step.ms }} ms</small></li>
        }
      </ol>
    </mat-expansion-panel>`,
})
class TraceList extends CatalogComponent<typeof TraceListApi> {
  protected readonly steps = computed(() =>
    (this.props().steps?.value() ?? []) as { title: string; why: string; tech: string; ms: number }[]);
}

export const geoCatalog = () => new BasicCatalogBase({
  id: CATALOG_ID,
  extraComponents: [
    createComponentImplementation(StatTileApi, StatTile),
    createComponentImplementation(BarListApi, BarList),
    createComponentImplementation(GeoMapApi, GeoMapNode),
    createComponentImplementation(TraceListApi, TraceList),
  ],
});
