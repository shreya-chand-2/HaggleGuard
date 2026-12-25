import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { lazy, Suspense, useState } from 'react';
import { BrowserRouter, Route, Routes, useNavigate } from 'react-router-dom';
import { ErrorBoundary, NotFoundPage } from './components/ErrorBoundary';
import { Layout } from './components/Layout';
import { hasSeenSplash, SplashScreen } from './components/SplashScreen';
import { ThemeProvider } from './theme/ThemeContext';

const HomePage = lazy(() => import('./pages/HomePage').then((m) => ({ default: m.HomePage })));
const DemoPage = lazy(() => import('./pages/DemoPage').then((m) => ({ default: m.DemoPage })));
const ResultsPage = lazy(() => import('./pages/ResultsPage').then((m) => ({ default: m.ResultsPage })));
const HowItWorksPage = lazy(() => import('./pages/HowItWorksPage').then((m) => ({ default: m.HowItWorksPage })));
const AgentCardPage = lazy(() => import('./pages/AgentCardPage').then((m) => ({ default: m.AgentCardPage })));
const InvoicePage = lazy(() => import('./pages/InvoicePage').then((m) => ({ default: m.InvoicePage })));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function PageFallback() {
  return (
    <div className="card" aria-label="Loading page">
      <div className="skeleton" style={{ height: '10rem' }} />
    </div>
  );
}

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
              <Suspense fallback={<PageFallback />}>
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
              </Suspense>
            </ErrorBoundary>
          )}
        </BrowserRouter>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
export default App;
