import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import { registerServiceWorker } from './lib/pwa';
import { applyAppIcon } from './lib/appIcon';
import { applyAccent, applyTheme } from './lib/theme';
import './styles.css';

applyTheme();
applyAccent();
applyAppIcon();

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

registerServiceWorker();
