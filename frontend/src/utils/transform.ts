import type { BackendDocument, UIDocument } from '../types/document';

const METADATA_FAILURE_SUMMARY = 'メタデータの自動生成に失敗しました';

export function sanitizeSummary(summary: string | null | undefined): string | null {
  if (!summary) return null;
  if (summary.includes(METADATA_FAILURE_SUMMARY)) {
    return '要約を生成できませんでしたが、テキスト抽出とファイル名推薦は完了しています。';
  }
  return summary;
}

export function toUIDocument(doc: BackendDocument): UIDocument {
  return {
    id: doc.id,
    filename: doc.filename,
    originalFilename: doc.original_filename,
    fileSize: doc.file_size,
    mimeType: doc.mime_type,
    status: doc.status,
    progress: doc.progress,
    title: doc.title,
    titleCandidates: doc.title ? [doc.title] : [],
    summary: sanitizeSummary(doc.summary),
    department: doc.department,
    documentType: doc.document_type,
    suggestedFilename: doc.suggested_filename,
    keywords: doc.metadata_json?.keywords ?? [],
    entities: doc.metadata_json?.entities ?? [],
    projectNames: doc.metadata_json?.project_names ?? [],
    customerNames: doc.metadata_json?.customer_names ?? [],
    productsOrEquipments: doc.metadata_json?.products_or_equipments ?? [],
    businessCategory: doc.metadata_json?.business_category ?? null,
    confidentiality: doc.metadata_json?.confidentiality ?? null,
    uploadedBy: doc.uploaded_by,
    createdAt: doc.created_at,
    updatedAt: doc.updated_at,
  };
}
