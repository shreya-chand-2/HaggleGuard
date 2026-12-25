import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useState } from 'react';
import { BrowserRouter, Route, Routes, useNavigate } from 'react-router-dom';
import { ErrorBoundary, NotFoundPage } from './components/ErrorBoundary';
import { Layout } from './components/Layout';
import { hasSeenSplash, SplashScreen } from './components/SplashScreen';
import { AgentCardPage } from './pages/AgentCardPage';
import { DemoPage } from './pages/DemoPage';
import { HomePage } from './pages/HomePage';
import { HowItWorksPage } from './pages/HowItWorksPage';
import { InvoicePage } from './pages/InvoicePage';
import { ResultsPage } from './pages/ResultsPage';
import { ThemeProvider } from './theme/ThemeContext';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function SplashRoute() {
  const navigate = useNavigate();
  return <SplashScreen autoAdvance={false} onDone={() => navigate('/')} />;
}

export function App() {
  const [toast, setToast] = useState<string | null>(null);
  const [showSplash, setShowSplash] = useState(() => !hasSeenSplash());

  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          {showSplash ? (
            <SplashScreen onDone={() => setShowSplash(false)} />
          ) : (
            <ErrorBoundary>
              <Routes>
                <Route path="/splash" element={<SplashRoute />} />
                <Route element={<Layout toastMessage={toast} onDismissToast={() => setToast(null)} />}>
                  <Route path="/" element={<HomePage />} />
                  <Route path="/demo" element={<DemoPage onToast={(msg) => setToast(msg)} />} />
                  <Route path="/results" element={<ResultsPage />} />
                  <Route path="/how-it-works" element={<HowItWorksPage />} />
                  <Route path="/agent-card" element={<AgentCardPage />} />
                  <Route path="/invoice/:invoiceNumber" element={<InvoicePage />} />
                  <Route path="*" element={<NotFoundPage />} />
                </Route>
              </Routes>
            </ErrorBoundary>
          )}
        </BrowserRouter>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
export default App;
