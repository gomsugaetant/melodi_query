import type { ComponentDef } from '/static/base/melodiJS/melodijs.js';
import type { SchemaTable, QueryResult } from '../types.js';

export const QueryStudioView: ComponentDef = {
  delimiters: ['[[', ']]'] as [string, string],
  data() {
    return {
      schemaSearch: '',
      expandedTables: {} as Record<string, boolean>,
      showSaveModal: false,
      saveTitle: '',
      saveDescription: '',
      saveShared: false,
      savingQuery: false,
      resultFilter: '',
    };
  },

  computed: {
    activeSql: {
      get(this: any): string {
        return this.$store.state.activeSql || '';
      },
      set(this: any, val: string) {
        this.$store.commit('SET_ACTIVE_SQL', val);
      },
    },
    activeLimit: {
      get(this: any): number {
        return this.$store.state.activeLimit || 500;
      },
      set(this: any, val: number) {
        this.$store.commit('SET_ACTIVE_LIMIT', Number(val) || 500);
      },
    },
    detectedParams(this: any): string[] {
      const sql = this.$store.state.activeSql || '';
      const matches = sql.match(/(?<!:):([A-Za-z_][A-Za-z0-9_]*)/g) || [];
      const seen: string[] = [];
      for (const m of matches) {
        const name = m.slice(1);
        if (!seen.includes(name)) seen.push(name);
      }
      return seen;
    },
    filteredTables(this: any): SchemaTable[] {
      const tables: SchemaTable[] = this.$store.state.schemaTables || [];
      const q = (this.schemaSearch || '').trim().toLowerCase();
      if (!q) return tables;
      return tables.filter(
        (t) =>
          t.table_name.toLowerCase().includes(q) ||
          t.module_name.toLowerCase().includes(q) ||
          t.columns.some((c) => c.name.toLowerCase().includes(q))
      );
    },
    schemaLoading(this: any): boolean {
      return Boolean(this.$store.state.schemaLoading);
    },
    executing(this: any): boolean {
      return Boolean(this.$store.state.executing);
    },
    queryResult(this: any): QueryResult | null {
      return this.$store.state.queryResult;
    },
    filteredRows(this: any): Record<string, any>[] {
      const res: QueryResult | null = this.$store.state.queryResult;
      if (!res || !res.rows) return [];
      const q = (this.resultFilter || '').trim().toLowerCase();
      if (!q) return res.rows;
      return res.rows.filter((row) =>
        res.columns.some((col) => {
          const v = row[col];
          return v !== null && v !== undefined && String(v).toLowerCase().includes(q);
        })
      );
    },
    error(this: any): string | null {
      return this.$store.state.error;
    },
    successMessage(this: any): string | null {
      return this.$store.state.successMessage;
    },
  },

  methods: {
    goTo(this: any, path: string) {
      this.$router.push(path);
    },
    toggleTable(this: any, tableName: string) {
      this.expandedTables = {
        ...this.expandedTables,
        [tableName]: !this.expandedTables[tableName],
      };
    },
    previewTable(this: any, tableName: string) {
      this.$store.commit('SET_ACTIVE_SQL', `SELECT * FROM ${tableName} LIMIT 100;`);
      this.$store.dispatch('executeQuery');
    },
    insertToken(this: any, token: string) {
      const current = this.$store.state.activeSql || '';
      const sep = current.endsWith(' ') || current.endsWith('\n') || !current ? '' : ' ';
      this.$store.commit('SET_ACTIVE_SQL', `${current}${sep}${token}`);
    },
    onSqlInput(this: any, e: Event) {
      const target = e.target as HTMLTextAreaElement;
      this.$store.commit('SET_ACTIVE_SQL', target.value);
    },
    onEditorKeydown(this: any, e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
        e.preventDefault();
        this.runQuery();
      }
    },
    updateParam(this: any, key: string, event: Event) {
      const target = event.target as HTMLInputElement;
      this.$store.commit('SET_ACTIVE_PARAM', { key, value: target.value });
    },
    runQuery(this: any) {
      this.$store.dispatch('executeQuery');
    },
    exportCsv(this: any) {
      this.$store.dispatch('exportQuery', 'csv');
    },
    exportJson(this: any) {
      this.$store.dispatch('exportQuery', 'json');
    },
    refreshSchema(this: any) {
      this.$store.dispatch('fetchSchema', true);
    },
    openSaveModal(this: any) {
      this.saveTitle = '';
      this.saveDescription = '';
      this.saveShared = false;
      this.showSaveModal = true;
    },
    async submitSaveQuery(this: any) {
      if (!this.saveTitle.trim()) return;
      this.savingQuery = true;
      const ok = await this.$store.dispatch('saveQuery', {
        title: this.saveTitle,
        description: this.saveDescription,
        is_shared: this.saveShared,
      });
      this.savingQuery = false;
      if (ok) {
        this.showSaveModal = false;
      }
    },
    formatCell(val: any): string {
      if (val === null || val === undefined) return 'NULL';
      if (typeof val === 'object') return JSON.stringify(val);
      return String(val);
    },
  },

  mounted(this: any) {
    if (!this.$store.state.schemaTables || this.$store.state.schemaTables.length === 0) {
      this.$store.dispatch('fetchSchema', false);
    }
  },

  template: { el: '#tpl-query-studio' },
};
