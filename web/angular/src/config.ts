import { inject } from '@angular/core';
import { provideClientHydration } from '@angular/platform-browser';
import { provideA2UI, provideMarkdownRenderer } from '@a2ui/angular';
import { App } from './app/app';
import { Asks } from './app/asks';
import { geoCatalog } from './app/catalog';

export const config = {
  providers: [provideClientHydration(),
    provideMarkdownRenderer(),
    provideA2UI(() => {
      const asks = inject(Asks);
      return {
        catalogs: [geoCatalog()],
        actionHandler: action => {
          if (action.name === 'ask') asks.questions.next(String((action.context as any)?.question ?? ''));
        },
      };
    }),
  ],
};
