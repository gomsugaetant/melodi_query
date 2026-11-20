import { MelodiStore } from '/static/base/melodiJS/index.js';
import type { StoreContext } from '/static/base/melodiJS/store.js';
import type {
  QueryState,
  SchemaTable,
  QueryResult,
  SavedQuery,
  AuditLogEntry,
} from './types.js';

const API_BASE = '/api/melodi_query';

async function apiFetch(path: string, options: RequestInit = {}): Promise<any> {
  const res = await fetch(`${API_BASE}${path}`, {
    credentials: 'same-origin',
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  });
  const data = await res.json().catch(() => ({ success: false, error: `HTTP ${res.status}` }));
  if (!res.ok || data.success === false) {
    throw new Error(data.error || `Erreur HTTP ${res.status}`);
  }
  return data;
}

export const store = new MelodiStore({
  state: {
    schemaTables: [] as SchemaTable[],
    schemaLoading: false,
    dialect: 'postgresql',
    activeSql: 'SELECT 1 AS test_connexion;',
    activeLimit: 500,
    activeParams: {} as Record<string, string>,
    queryResult: null as QueryResult | null,
    executing: false,
    savedQueries: [] as SavedQuery[],
    savedLoading: false,
    historyItems: [] as AuditLogEntry[],
    historyTotal: 0,
    historyPage: 1,
    historyTotalPages: 1,
    historyLoading: false,
    error: null as string | null,
    successMessage: null as string | null,
  } as QueryState,

  mutations: {
    SET_SCHEMA(state: QueryState, payload: { tables: SchemaTable[]; dialect?: string }) {
      state.schemaTables = payload.tables || [];
      if (payload.dialect) state.dialect = payload.dialect;
    },
    SET_SCHEMA_LOADING(state: QueryState, loading: boolean) {
      state.schemaLoading = loading;
    },
    SET_ACTIVE_SQL(state: QueryState, sql: string) {
      state.activeSql = sql;
    },
    SET_ACTIVE_LIMIT(state: QueryState, limit: number) {
      state.activeLimit = limit;
    },
    SET_ACTIVE_PARAM(state: QueryState, payload: { key: string; value: string }) {
      state.activeParams = { ...state.activeParams, [payload.key]: payload.value };
    },
    SET_QUERY_RESULT(state: QueryState, result: QueryResult | null) {
      state.queryResult = result;
    },
    SET_EXECUTING(state: QueryState, executing: boolean) {
      state.executing = executing;
    },
    SET_SAVED_QUERIES(state: QueryState, items: SavedQuery[]) {
      state.savedQueries = items || [];
    },
    SET_SAVED_LOADING(state: QueryState, loading: boolean) {
      state.savedLoading = loading;
    },
    SET_HISTORY(
      state: QueryState,
      payload: { items: AuditLogEntry[]; total: number; page: number; total_pages: number }
    ) {
      state.historyItems = payload.items || [];
      state.historyTotal = payload.total || 0;
      state.historyPage = payload.page || 1;
      state.historyTotalPages = payload.total_pages || 1;
    },
    SET_HISTORY_LOADING(state: QueryState, loading: boolean) {
      state.historyLoading = loading;
    },
    SET_ERROR(state: QueryState, error: string | null) {
      state.error = error;
    },
    SET_SUCCESS_MESSAGE(state: QueryState, msg: string | null) {
      state.successMessage = msg;
    },
  },

  actions: {
    async fetchSchema(ctx: StoreContext, refresh = false) {
      ctx.commit('SET_SCHEMA_LOADING', true);
      try {
        const data = await apiFetch(`/schema${refresh ? '?refresh=1' : ''}`);
        ctx.commit('SET_SCHEMA', { tables: data.tables || [], dialect: data.dialect });
      } catch (err: any) {
        ctx.commit('SET_ERROR', err.message || 'Impossible de charger le schéma.');
      } finally {
        ctx.commit('SET_SCHEMA_LOADING', false);
      }
    },

    async executeQuery(ctx: StoreContext) {
      ctx.commit('SET_EXECUTING', true);
      ctx.commit('SET_ERROR', null);
      ctx.commit('SET_SUCCESS_MESSAGE', null);
      try {
        const data = await apiFetch('/execute', {
          method: 'POST',
          body: JSON.stringify({
            sql: ctx.state.activeSql,
            params: ctx.state.activeParams,
            limit: ctx.state.activeLimit,
          }),
        });
        ctx.commit('SET_QUERY_RESULT', data);
      } catch (err: any) {
        ctx.commit('SET_ERROR', err.message || 'Erreur lors de l’exécution SQL.');
      } finally {
        ctx.commit('SET_EXECUTING', false);
      }
    },

    async exportQuery(ctx: StoreContext, format: 'csv' | 'json') {
      ctx.commit('SET_ERROR', null);
      try {
        const res = await fetch(`${API_BASE}/export`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            sql: ctx.state.activeSql,
            params: ctx.state.activeParams,
            limit: ctx.state.activeLimit,
            format,
          }),
        });
        if (!res.ok) {
          const errData = await res.json().catch(() => ({}));
          throw new Error(errData.error || `Erreur export HTTP ${res.status}`);
        }
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `melodi_query_export.${format}`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
      } catch (err: any) {
        ctx.commit('SET_ERROR', err.message || 'Erreur lors de l’export.');
      }
    },

    async fetchSavedQueries(ctx: StoreContext, search = '') {
      ctx.commit('SET_SAVED_LOADING', true);
      try {
        const q = search ? `?search=${encodeURIComponent(search)}` : '';
        const data = await apiFetch(`/saved${q}`);
        ctx.commit('SET_SAVED_QUERIES', data.items || []);
      } catch (err: any) {
        ctx.commit('SET_ERROR', err.message || 'Erreur lors du chargement des requêtes sauvegardées.');
      } finally {
        ctx.commit('SET_SAVED_LOADING', false);
      }
    },

    async saveQuery(
      ctx: StoreContext,
      payload: { title: string; description: string; is_shared: boolean }
    ) {
      ctx.commit('SET_ERROR', null);
      try {
        await apiFetch('/saved', {
          method: 'POST',
          body: JSON.stringify({
            ...payload,
            sql_text: ctx.state.activeSql,
          }),
        });
        ctx.commit('SET_SUCCESS_MESSAGE', 'Requête sauvegardée avec succès.');
        await ctx.dispatch('fetchSavedQueries');
        return true;
      } catch (err: any) {
        ctx.commit('SET_ERROR', err.message || 'Impossible de sauvegarder la requête.');
        return false;
      }
    },

    async deleteSavedQuery(ctx: StoreContext, queryId: string) {
      ctx.commit('SET_ERROR', null);
      try {
        await apiFetch(`/saved/${encodeURIComponent(queryId)}/delete`, {
          method: 'DELETE',
        });
        ctx.commit('SET_SUCCESS_MESSAGE', 'Requête supprimée.');
        await ctx.dispatch('fetchSavedQueries');
      } catch (err: any) {
        ctx.commit('SET_ERROR', err.message || 'Impossible de supprimer la requête.');
      }
    },

    async fetchHistory(ctx: StoreContext, payload: { page?: number; status?: string } = {}) {
      ctx.commit('SET_HISTORY_LOADING', true);
      try {
        const page = payload.page || 1;
        const statusParam = payload.status ? `&status=${encodeURIComponent(payload.status)}` : '';
        const data = await apiFetch(`/history?page=${page}&per_page=30${statusParam}`);
        ctx.commit('SET_HISTORY', data);
      } catch (err: any) {
        ctx.commit('SET_ERROR', err.message || 'Impossible de charger l’historique.');
      } finally {
        ctx.commit('SET_HISTORY_LOADING', false);
      }
    },
  },
});
