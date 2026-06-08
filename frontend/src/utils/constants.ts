export const DEPARTMENTS = [
  '営業部', '開発部', '品質保証部', '製造部', '人事部', '総務部', 'unknown',
] as const;

export const DOCUMENT_TYPES = [
  '報告書', '議事録', '提案書', '仕様書', '設計書', '手順書',
  '契約書', '見積書', '請求書', 'マニュアル', '稟議書', '調査資料', '画像', 'unknown',
] as const;

export const ENTITY_TYPES = [
  'customer', 'department', 'project', 'product',
  'equipment', 'person', 'organization', 'location', 'other',
] as const;

export const POLLING_INTERVAL_MS = 3000;
export const MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024; // 50MB
export const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.pptx', '.xlsx', '.png', '.jpg', '.jpeg', '.txt', '.csv'];
