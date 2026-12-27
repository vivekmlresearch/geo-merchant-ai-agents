import { bootstrapApplication, BootstrapContext } from '@angular/platform-browser';
import { provideServerRendering, withRoutes, RenderMode } from '@angular/ssr';
import { App } from './app/app';
import { config } from './config';
export default (context: BootstrapContext) => bootstrapApplication(App, {
  providers: [...config.providers, provideServerRendering(withRoutes([{path:'**',renderMode:RenderMode.Prerender}]))]
},context);
