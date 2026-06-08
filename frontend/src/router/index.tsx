import { createBrowserRouter } from 'react-router-dom';
import { AuthGuard } from './AuthGuard';
import { MainLayout } from '../layouts/MainLayout';
import { LoginPage } from '../pages/LoginPage';
import { DashboardPage } from '../pages/DashboardPage';
import { UploadPage } from '../pages/UploadPage';
import { DocumentsPage } from '../pages/DocumentsPage';
import { DocumentDetailPage } from '../pages/DocumentDetailPage';
import { DeletedDocumentsPage } from '../pages/DeletedDocumentsPage';
import { ChatPage } from '../pages/ChatPage';

export const router = createBrowserRouter([
  {
    path: '/login',
    element: <LoginPage />,
  },
  {
    element: <AuthGuard />,
    children: [
      {
        element: <MainLayout />,
        children: [
          { index: true, element: <DashboardPage /> },
          { path: 'upload', element: <UploadPage /> },
          { path: 'documents', element: <DocumentsPage /> },
          { path: 'documents/:id', element: <DocumentDetailPage /> },
          { path: 'admin/deleted-documents', element: <DeletedDocumentsPage /> },
          { path: 'chat', element: <ChatPage /> },
        ],
      },
    ],
  },
]);
