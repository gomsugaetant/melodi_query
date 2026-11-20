import { createApp } from '/static/base/melodiJS/index.js';
import { router } from './router.js';
import { store } from './store.js';

function startQueryApp(): void {
  const mountEl = document.getElementById('query-app');
  if (!mountEl) return;

  const app = createApp({
    template: `
      <div class="melodi-query-spa">
        <router-view></router-view>
      </div>
    `,
  });

  app.use(router);
  app.use(store);
  app.mount(mountEl);
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', startQueryApp);
} else {
  setTimeout(startQueryApp, 0);
}
