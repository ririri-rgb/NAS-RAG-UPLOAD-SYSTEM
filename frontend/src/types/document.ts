// Backend response types (match actual backend schemas exactly)
export type DocumentStatus =
  | 'pending'
  | 'uploading'
  | 'analyzing'
  | 'processing'
  | 'completed'
  | 'ready'
  | 'error'
  | 'failed'
  | 'final';

export type EntityType = 'customer' | 'department' | 'project' | 'product' | 'equipment' | 'person' | 'organization' | 'location' | 'other';

export interface Entity {
  name: string;
  entity_type: EntityType;
}

// Actual backend DocumentOut schema (FLAT structure)
export interface BackendDocument {
  id: string;
  filename: string;
  original_filename: string;
  file_size: number;
  mime_type: string | null;
  status: DocumentStatus;
  progress: number;
  title: string | null;
  summary: string | null;
  department: string | null;
  document_type: string | null;
  suggested_filename: string | null;
  metadata_json: {
    keywords?: string[];
    entities?: Entity[];
    project_names?: string[];
    customer_names?: string[];
    products_or_equipments?: string[];
    business_category?: string | null;
    confidentiality?: string | null;
  } | null;
  uploaded_by: string;
  created_at: string;
  updated_at: string;
}

// UI-friendly document type
export interface UIDocument {
  id: string;
  filename: string;
  originalFilename: string;
  fileSize: number;
  mimeType: string | null;
  status: DocumentStatus;
  progress: number;
  title: string | null;
  titleCandidates: string[];
  summary: string | null;
  department: string | null;
  documentType: string | null;
  suggestedFilename: string | null;
  keywords: string[];
  entities: Entity[];
  projectNames: string[];
  customerNames: string[];
  productsOrEquipments: string[];
  businessCategory: string | null;
  confidentiality: string | null;
  uploadedBy: string;
  createdAt: string;
  updatedAt: string;
}

export interface DocumentStatusResponse {
  document_id: string;
  status: DocumentStatus;
  progress: number;
}

export interface UploadResponse {
  document_id: string;
  job_id: string;
  status: 'processing';
}

export interface DocumentListItem {
  id: string;
  filename: string;
  status: DocumentStatus;
  title: string | null;
  summary: string | null;
  department: string | null;
  document_type: string | null;
  suggested_filename: string | null;
  keywords: string[];
  customer_names: string[];
  project_names: string[];
  created_at: string;
  updated_at: string | null;
}

export interface DeletedDocumentListItem extends DocumentListItem {
  deleted_at: string;
  deleted_by: string | null;
}

export interface DocumentListResponse {
  items: DocumentListItem[];
  total: number;
}

export interface DeletedDocumentListResponse {
  items: DeletedDocumentListItem[];
  total: number;
}

export interface MetadataCommitRequest {
  metadata: {
    title?: string | null;
    selected_title: string;
    summary: string;
    department: string | null;
    document_type: string | null;
    keywords: string[];
    project_names: string[];
    customer_names: string[];
    entities: Entity[];
    products_or_equipments: string[];
    suggested_filename: string | null;
  };
}

export interface MetadataCommitResponse {
  document_id: string;
  status: 'final';
}

export interface RestoreDocumentResponse {
  document_id: string;
  status: DocumentStatus;
}

export interface DocumentFilters {
  page?: number;
  limit?: number;
  department?: string;
  document_type?: string;
  customer?: string;
  status?: string;
}
