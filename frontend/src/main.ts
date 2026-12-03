import { bootstrapApplication } from '@angular/platform-browser';
import { appConfig } from './app/app.config';
import { App } from './app/app';
import { iniciarTelemetria } from './app/core/telemetria';

iniciarTelemetria();

bootstrapApplication(App, appConfig)
  .catch((err) => console.error(err));
