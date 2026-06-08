import { http, HttpResponse, delay } from 'msw';

export const handlers = [
  // Auth: Login
  http.post('/api/auth/login', async () => {
    await delay(300);
    return HttpResponse.json({
      access_token: 'mock-jwt-token-abc123',
      token_type: 'bearer',
    });
  }),

  // Auth: Current User
  http.get('/api/users/me', async () => {
    await delay(100);
    return HttpResponse.json({
      id: '00000000-0000-0000-0000-000000000001',
      username: 'testuser',
      role: 'admin',
      is_active: true,
      created_at: '2026-01-01T00:00:00Z',
    });
  }),

  // Documents: Upload
  http.post('/api/upload', async () => {
    await delay(500);
    return HttpResponse.json(
      {
        upload_id: '11111111-1111-1111-1111-111111111111',
        file_name: 'sample_report.pdf',
      },
      { status: 201 }
    );
  }),

  // Documents: Analyze
  http.post('/api/analyze/:id', async () => {
    await delay(100);
    return HttpResponse.json({ status: 'processing' }, { status: 202 });
  }),

  // Documents: Status Polling
  http.get('/api/status/:id', async ({ params }) => {
    await delay(200);
    return HttpResponse.json({
      document_id: params.id,
      status: 'completed',
      progress: 100,
    });
  }),

  // Documents: Detail
  http.get('/api/documents/:id', async ({ params }) => {
    await delay(200);
    return HttpResponse.json({
      id: params.id,
      filename: 'sample_report.pdf',
      original_filename: 'sample_report.pdf',
      file_size: 102400,
      mime_type: 'application/pdf',
      status: 'completed',
      progress: 100,
      title: '品質管理月次レポート 2026年5月',
      summary:
        '本レポートは2026年5月の品質管理活動をまとめたものです。製品Aの不良率は前月比0.5%改善し、目標値を達成しました。設備保全活動においては、予防保全の実施率が95%に達しています。',
      department: '品質保証部',
      document_type: '報告書',
      suggested_filename: '2026年5月_品質管理月次レポート_品質保証部.pdf',
      metadata_json: {
        keywords: ['品質管理', '月次レポート', '不良率', '予防保全'],
        entities: [
          { name: 'A社', entity_type: 'customer' },
          { name: '品質保証部', entity_type: 'department' },
          { name: '製品A', entity_type: 'product' },
        ],
        project_names: ['品質改善プロジェクト'],
        customer_names: ['A社', 'B社'],
        products_or_equipments: ['製品A', '検査装置X'],
      },
      uploaded_by: '00000000-0000-0000-0000-000000000001',
      created_at: '2026-05-20T10:00:00Z',
      updated_at: '2026-05-20T10:05:00Z',
    });
  }),

  http.get('/api/documents/:id/file', async () => {
    await delay(100);
    return new HttpResponse(new Blob(['%PDF-1.4 test'], { type: 'application/pdf' }), {
      status: 200,
      headers: { 'Content-Type': 'application/pdf' },
    });
  }),

  http.get('/api/documents/:id/preview/text', async () => {
    await delay(100);
    return HttpResponse.json({
      document_id: '11111111-1111-1111-1111-111111111111',
      text: '抽出テキストプレビュー本文',
    });
  }),

  // Documents: List
  http.get('/api/documents', async () => {
    await delay(200);
    return HttpResponse.json(
      [
        {
          document_id: '11111111-1111-1111-1111-111111111111',
          file_name: 'sample_report.pdf',
          file_size: 102400,
          file_type: 'application/pdf',
          status: 'final',
          title: '品質管理月次レポート 2026年5月',
          summary: '2026年5月の品質管理活動をまとめたレポートです。',
          department: '品質保証部',
          document_type: '報告書',
          suggested_filename: '2026年5月_品質管理月次レポート_品質保証部.pdf',
          keywords: ['品質管理', '月次レポート', '不良率'],
          customer_names: ['A社'],
          project_names: ['品質改善プロジェクト'],
          created_at: '2026-05-20T10:00:00Z',
          updated_at: '2026-05-20T10:05:00Z',
        },
        {
          document_id: '33333333-3333-3333-3333-333333333333',
          file_name: 'proposal_b.docx',
          file_size: 204800,
          file_type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
          status: 'completed',
          title: 'B社向け提案書',
          summary: 'B社向けの新製品提案書です。',
          department: '営業部',
          document_type: '提案書',
          suggested_filename: 'B社向け_新製品提案書.pdf',
          keywords: ['提案', '新製品'],
          customer_names: ['B社'],
          project_names: [],
          created_at: '2026-05-18T14:00:00Z',
          updated_at: '2026-05-18T14:00:00Z',
        },
        {
          document_id: '44444444-4444-4444-4444-444444444444',
          file_name: 'meeting_notes.txt',
          file_size: 4096,
          file_type: 'text/plain',
          status: 'final',
          title: '開発部門定例会議議事録',
          summary: '開発部門の月次定例会議の議事録です。',
          department: '開発部',
          document_type: '議事録',
          suggested_filename: '開発部門定例会議議事録.pdf',
          keywords: ['議事録', '定例会'],
          customer_names: [],
          project_names: ['開発部門定例'],
          created_at: '2026-05-15T09:00:00Z',
          updated_at: '2026-05-15T09:00:00Z',
        },
      ]
    );
  }),

  // Documents: Commit Metadata
  http.put('/api/documents/:id/metadata/commit', async ({ params }) => {
    await delay(300);
    return HttpResponse.json({
      document_id: params.id,
      status: 'final',
    });
  }),

  http.delete('/api/documents/:id', async () => {
    await delay(100);
    return new HttpResponse(null, { status: 204 });
  }),

  http.get('/api/admin/documents/deleted', async () => {
    await delay(100);
    return HttpResponse.json([
      {
        document_id: '55555555-5555-5555-5555-555555555555',
        file_name: 'deleted_report.pdf',
        status: 'completed',
        title: '削除済みレポート',
        summary: '削除済み一覧に表示される文書です。',
        department: '管理部',
        document_type: '報告書',
        suggested_filename: '削除済みレポート.pdf',
        keywords: ['削除済み'],
        customer_names: [],
        project_names: [],
        created_at: '2026-05-01T10:00:00Z',
        updated_at: '2026-05-02T10:00:00Z',
        deleted_at: '2026-05-03T10:00:00Z',
        deleted_by: '00000000-0000-0000-0000-000000000001',
      },
    ]);
  }),

  http.post('/api/admin/documents/:id/restore', async ({ params }) => {
    await delay(100);
    return HttpResponse.json({
      document_id: params.id,
      status: 'completed',
    });
  }),

  http.delete('/api/admin/documents/:id/purge', async () => {
    await delay(100);
    return new HttpResponse(null, { status: 204 });
  }),

  // RAG: Query
  http.post('/api/rag/query', async () => {
    await delay(800);
    return HttpResponse.json({
      answer:
        '品質管理月次レポートによると、2026年5月の製品Aの不良率は前月比**0.5%改善**し、目標値を達成しました。\n\n予防保全の実施率は**95%**に達しており、設備稼働率の向上に貢献しています。',
      sources: [
        {
          chunk_id: 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
          content:
            '2026年5月の品質管理活動について。製品Aの不良率は前月比0.5%改善し、年間目標の2.0%以下を達成。',
          document_id: '11111111-1111-1111-1111-111111111111',
          title: '品質管理月次レポート 2026年5月',
          score: 0.92,
        },
        {
          chunk_id: 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
          content:
            '設備保全活動の報告。予防保全実施率95%達成。定期点検スケジュールの遵守率も向上。',
          document_id: '11111111-1111-1111-1111-111111111111',
          title: '品質管理月次レポート 2026年5月',
          score: 0.85,
        },
      ],
    });
  }),
];
