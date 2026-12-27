import { Component, CUSTOM_ELEMENTS_SCHEMA, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { A2uiRendererService, SurfaceComponent } from '@a2ui/angular';
import { runAgent, type AguiEvent } from '../../../core/protocol';
import { Asks } from './asks';

interface Turn {
  id: number;
  question: string;
  steps: { name: string; busy: boolean }[];
  surfaceId?: string;
  traceId?: string;
  busy: boolean;
  error?: string;
}

@Component({
  selector: 'geo-root',
  schemas: [CUSTOM_ELEMENTS_SCHEMA],
  imports: [MatButtonModule, MatFormFieldModule, MatInputModule, MatProgressBarModule, SurfaceComponent],
  template: `
    <header>
      <h1>Merchant AI</h1>
      @defer (on idle) { <mv-lab-link></mv-lab-link> } @placeholder { <a href="/twin.html">Decision lab</a> }
      <button matButton="outlined" (click)="about.showModal()">How it works</button>
    </header>
    <main>
      @if (!turns().length) {
        <section id="welcome">
          <p class="hero">Ask a city a question.</p>
          <p>Places, traffic and street assets, answered on a map, with every step explained.</p>
          <div class="row">
            @for (s of starters; track s) { <button matButton="tonal" (click)="ask(s)">{{ s }}</button> }
          </div>
        </section>
      }
      @for (turn of turns(); track turn.id) {
        <article class="turn">
          <h2>{{ turn.question }}</h2>
          <div class="status" aria-live="polite">
            @for (step of turn.steps; track step.name) { <span class="pill" [class.busy]="step.busy">{{ step.name }}</span> }
          </div>
          @if (turn.traceId) { <a style="color:#b8d5ff" [href]="'/activity.html#' + turn.traceId">View agent trace</a> }
          @if (turn.busy) { <mat-progress-bar mode="indeterminate" aria-label="Working" /> }
          @if (turn.surfaceId) { <a2ui-surface [surfaceId]="turn.surfaceId" /> }
          @if (turn.error) { <p class="error">{{ turn.error }}</p> }
        </article>
      }
    </main>
    <form id="form" (submit)="submit($event, box)">
      <mat-form-field appearance="outline" subscriptSizing="dynamic">
        <mat-label>Ask about places, traffic, reach or street assets</mat-label>
        <input matInput #box maxlength="500" autocomplete="off">
      </mat-form-field>
      <button matButton="filled">Ask</button>
    </form>
    <dialog #about id="about">
      <h2>What is working behind the screen</h2>
      <ul id="tech">
        @for (t of tech(); track t.name) { <li><small>{{ t.layer }}</small><strong>{{ t.name }}</strong><p>{{ t.plain }}</p></li> }
      </ul>
      <button matButton (click)="about.close()">Close</button>
    </dialog>`,
})
export class App {
  protected readonly starters = [
    'business: Compare pricing and stock',
    'business: Evaluate supplier terms and delivery risk',
    'Where are cafes densest in shoreditch?',
    'Worst traffic bottlenecks in westminster?',
    'Find utility pole observations in san francisco',
    'What is reachable within 15 minutes walking from shoreditch?',
    'Which areas can shoreditch and canary wharf cover within 20 minutes by bike?',
    'Compare 5, 10 and 15 minute walks from shoreditch',
    'Where should I open a cafe: shoreditch, westminster or canary wharf?',
    'Plan deliveries with 3 vans from shoreditch and canary wharf to 14 stops',
  ];
  protected readonly turns = signal<Turn[]>([]);
  protected readonly tech = signal<{ name: string; layer: string; plain: string }[]>([]);
  private readonly renderer = inject(A2uiRendererService);
  private readonly threadId = `thread-${Date.now().toString(36)}`;
  private sessionId?: string;
  private running?: AbortController;
  private count = 0;

  constructor() {
    if (typeof window !== 'undefined') fetch('/v1/explain').then(r => r.json()).then(b => this.tech.set(b.tech)).catch(() => {});
    inject(Asks).questions.pipe(takeUntilDestroyed()).subscribe(q => this.ask(q));
  }

  protected submit(event: Event, box: HTMLInputElement) {
    event.preventDefault();
    const question = box.value.trim();
    if (question.length < 3) return;
    box.value = '';
    this.ask(question);
  }

  protected async ask(question: string) {
    this.running?.abort();
    const running = (this.running = new AbortController());
    const id = ++this.count;
    this.turns.update(t => [{ id, question, steps: [], busy: true }, ...t]);
    const patch = (change: (turn: Turn) => Partial<Turn>) =>
      this.turns.update(all => all.map(t => (t.id === id ? { ...t, ...change(t) } : t)));
    try {
      const token = await (window as any).getIdToken?.();
      await runAgent(question, { threadId: this.threadId, sessionId: this.sessionId, token, appCheck: await (window as any).getAppCheckToken?.() },
        event => this.handle(event, patch), running.signal);
    } catch (error: any) {
      patch(() => ({ error: error.name === 'AbortError' ? 'Stopped.' : error.message }));
    }
    patch(t => ({ busy: false, steps: t.steps.map(s => ({ ...s, busy: false })) }));
  }

  private handle(event: AguiEvent, patch: (change: (turn: Turn) => Partial<Turn>) => void) {
    if (event.type === 'CUSTOM' && event['name'] === 'geo.trace') {
      patch(() => ({ traceId: event['value'].traceId }));
    } else if (event.type === 'STEP_STARTED') {
      patch(t => ({ steps: [...t.steps, { name: event['stepName'], busy: true }] }));
    } else if (event.type === 'STEP_FINISHED') {
      patch(t => ({ steps: t.steps.map(s => (s.name === event['stepName'] ? { ...s, busy: false } : s)) }));
    } else if (event.type === 'CUSTOM' && event['name'] === 'geo.session') {
      this.sessionId = event['value'].sessionId;
    } else if (event.type === 'ACTIVITY_SNAPSHOT' && event['activityType'] === 'a2ui-surface') {
      const operations = event['content'].a2ui_operations;
      this.renderer.processMessages(operations);
      patch(() => ({ surfaceId: operations[0].createSurface.surfaceId }));
    } else if (event.type === 'RUN_ERROR') {
      patch(() => ({ error: event['message'] }));
    }
  }
}
