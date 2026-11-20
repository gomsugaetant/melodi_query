export interface SchemaColumn {
  name: string;
  type: string;
  nullable: boolean;
}

export interface SchemaTable {
  table_name: string;
  module_name: string;
  columns: SchemaColumn[];
}

export interface QueryResult {
  columns: string[];
  rows: Record<string, any>[];
  row_count: number;
  limit: number;
  truncated: boolean;
  execution_time_ms: number;
  parameters: string[];
}

export interface SavedQuery {
  id: string;
  title: string;
  description: string;
  sql_text: string;
  parameters_schema: Array<{ name: string; default?: string }>;
  is_shared: boolean;
  tags: string[];
  created_by_user_id: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface AuditLogEntry {
  id: string;
  user_id: string | null;
  user_email: string | null;
  sql_text: string;
  status: 'success' | 'blocked' | 'error';
  error_message: string | null;
  row_count: number;
  execution_time_ms: number;
  executed_at: string | null;
}

export interface QueryState {
  schemaTables: SchemaTable[];
  schemaLoading: boolean;
  dialect: string;
  activeSql: string;
  activeLimit: number;
  activeParams: Record<string, string>;
  queryResult: QueryResult | null;
  executing: boolean;
  savedQueries: SavedQuery[];
  savedLoading: boolean;
  historyItems: AuditLogEntry[];
  historyTotal: number;
  historyPage: number;
  historyTotalPages: number;
  historyLoading: boolean;
  error: string | null;
  successMessage: string | null;
}
