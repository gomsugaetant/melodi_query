import type { ComponentDef } from '/static/base/melodiJS/melodijs.js';
import type { SavedQuery } from '../types.js';

export const SavedQueriesView: ComponentDef = {
  delimiters: ['[[', ']]'] as [string, string],
  data() {
    return {
      search: '',
    };
  },

  computed: {
    savedQueries(this: any): SavedQuery[] {
      return this.$store.state.savedQueries || [];
    },
    loading(this: any): boolean {
      return Boolean(this.$store.state.savedLoading);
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
    onSearch(this: any) {
      this.$store.dispatch('fetchSavedQueries', this.search);
    },
    loadInStudio(this: any, item: SavedQuery) {
      this.$store.commit('SET_ACTIVE_SQL', item.sql_text);
      this.$router.push('/studio');
      this.$store.dispatch('executeQuery');
    },
    deleteQuery(this: any, id: string) {
      if (confirm('Supprimer cette requête sauvegardée ?')) {
        this.$store.dispatch('deleteSavedQuery', id);
      }
    },
  },

  mounted(this: any) {
    this.$store.dispatch('fetchSavedQueries', '');
  },

  template: { el: '#tpl-query-saved' },
};
