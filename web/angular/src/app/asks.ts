import { Injectable } from '@angular/core';
import { Subject } from 'rxjs';

/** Carries A2UI button actions from a rendered surface back to the app. */
@Injectable({ providedIn: 'root' })
export class Asks {
  readonly questions = new Subject<string>();
}
