import { MelodiRouter } from '/static/base/melodiJS/index.js';
import type { RouteDef } from '/static/base/melodiJS/router.js';
import { QueryStudioView } from './views/QueryStudioView.js';
import { SavedQueriesView } from './views/SavedQueriesView.js';
import { HistoryView } from './views/HistoryView.js';

const routes: RouteDef[] = [
  { path: '/', component: QueryStudioView },
  { path: '/studio', component: QueryStudioView },
  { path: '/saved', component: SavedQueriesView },
  { path: '/history', component: HistoryView },
  { path: '*', component: QueryStudioView },
];

export const router = new MelodiRouter({
  mode: 'hash',
  routes,
});
