export interface UserOut {
  id: number;
  seller_id: number;
  email: string;
  full_name: string;
  role: string;
  business_name: string;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  user: UserOut;
}

export interface FeatureContribution {
  feature: string;
  label: string;
  value: string | number;
  impact_on_probability: number;
  direction: string;
}

export interface PredictionSummary {
  id: number;
  order_id: number;
  external_order_id?: string | null;
  model_version: string;
  is_demo_model: boolean;
  rto_probability: number;
  risk_percentage: number;
  risk_category: "LOW" | "MEDIUM" | "HIGH" | string;
  suggested_action: string;
  explanation_summary: string;
  feature_contributions: FeatureContribution[];
  pincode_data_source: string;
  thresholds_used: Record<string, unknown>;
  predicted_at: string;
}

export interface OrderItem {
  id: number;
  external_order_id: string;
  external_customer_id: string;
  order_date: string;
  shipment_date?: string | null;
  pincode: string;
  order_value: number;
  payment_method: string;
  product_category: string;
  source: string;
  is_synthetic: boolean;
  outcome_status: string;
  outcome_reason?: string | null;
  latest_prediction?: PredictionSummary | null;
  created_at: string;
}

export interface OrderListResponse {
  items: OrderItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface DataImportItem {
  id: number;
  filename: string;
  source: string;
  status: string;
  total_rows: number;
  successful_rows: number;
  failed_rows: number;
  duplicate_rows: number;
  is_synthetic: boolean;
  errors: Array<{ row: number; field: string; message: string }>;
  warnings: Array<{ row: number; field: string; message: string }>;
  created_at: string;
}

export interface InterventionItem {
  id: number;
  order_id: number;
  external_order_id: string;
  pincode: string;
  order_value: number;
  payment_method: string;
  risk_category?: string | null;
  rto_probability?: number | null;
  recommended_action: string;
  approved_action?: string | null;
  executed_action?: string | null;
  execution_status: string;
  customer_response: string;
  intervention_cost: number;
  provider_mode: string;
  order_outcome: string;
  notes?: string | null;
  created_at: string;
  approved_at?: string | null;
  executed_at?: string | null;
  responded_at?: string | null;
}

export interface NotificationLogItem {
  id: number;
  order_id: number;
  intervention_id?: number | null;
  channel: string;
  provider: string;
  is_dry_run: boolean;
  recipient: string;
  message_body: string;
  delivery_status: string;
  retry_count: number;
  error_message?: string | null;
  created_at: string;
}

export interface ModelRegistryItem {
  id: number;
  version: string;
  algorithm: string;
  is_active: boolean;
  is_synthetic_demo: boolean;
  training_rows: number;
  validation_rows: number;
  test_rows: number;
  positive_rate?: number | null;
  metrics: Record<string, any>;
  candidate_comparison: Record<string, any>;
  calibration_report: Record<string, any>;
  feature_importance: Record<string, number>;
  fairness_report: Record<string, any>;
  feature_metadata: Record<string, any>;
  notes?: string | null;
  trained_at: string;
}

export interface SellerSettings {
  seller_id: number;
  business_name: string;
  store_platform: string;
  currency: string;
  low_risk_threshold: number;
  high_risk_threshold: number;
  thresholds_are_provisional: boolean;
  intervention_rules: Record<string, any>;
  cost_assumptions: Record<string, number>;
  notification_config: Record<string, any>;
  integration_config: Record<string, any>;
}
