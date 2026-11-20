import type { ComponentDef } from '/static/base/melodiJS/melodijs.js';
import type { AuditLogEntry } from '../types.js';

export const HistoryView: ComponentDef = {
  delimiters: ['[[', ']]'] as [string, string],
  data() {
    return {
      statusFilter: '',
    };
  },

  computed: {
    items(this: any): AuditLogEntry[] {
      return this.$store.state.historyItems || [];
    },
    page(this: any): number {
      return this.$store.state.historyPage || 1;
    },
    totalPages(this: any): number {
      return this.$store.state.historyTotalPages || 1;
    },
    loading(this: any): boolean {
      return Boolean(this.$store.state.historyLoading);
    },
  },

  methods: {
    goTo(this: any, path: string) {
      this.$router.push(path);
    },
    loadPage(this: any, page: number) {
      this.$store.dispatch('fetchHistory', { page, status: this.statusFilter });
    },
    onFilterChange(this: any) {
      this.loadPage(1);
    },
    reuseSql(this: any, sql: string) {
      this.$store.commit('SET_ACTIVE_SQL', sql);
      this.$router.push('/studio');
    },
  },

  mounted(this: any) {
    this.loadPage(1);
  },

  template: { el: '#tpl-query-history' },
};
