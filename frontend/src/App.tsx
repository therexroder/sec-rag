import React from 'react';
import ChatPage from './pages/ChatPage';
import DocumentsPage from './pages/DocumentsPage';
import { Button } from '@/components/ui/button';
import { FileText, MessageSquareText } from 'lucide-react';

export default function App() {
  const [activeTab, setActiveTab] = React.useState<'chat' | 'documents'>('chat');

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
      {/* Top tab bar */}
      <div className="sticky top-0 z-10 bg-white/80 dark:bg-gray-800/80 backdrop-blur border-b border-gray-200 dark:border-gray-700">
        <div className="mx-auto max-w-4xl px-4 py-3 flex items-center gap-2">
          <Button
            variant={activeTab === 'chat' ? 'default' : 'ghost'}
            onClick={() => setActiveTab('chat')}
            className="gap-2"
          >
            <MessageSquareText className="w-4 h-4" />
            Chat
          </Button>
          <Button
            variant={activeTab === 'documents' ? 'default' : 'ghost'}
            onClick={() => setActiveTab('documents')}
            className="gap-2"
          >
            <FileText className="w-4 h-4" />
            Documents
          </Button>
        </div>
      </div>

      {/* Content */}
      {activeTab === 'chat' ? <ChatPage /> : <DocumentsPage />}
    </div>
  );
}

