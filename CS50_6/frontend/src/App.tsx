import { lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import Layout from './components/Layout';

// Route-level code splitting: visitors landing on /, /login, /pricing no longer
// download the heavy /app bundle (Home + KLineChart + panels). Each page is its
// own chunk, loaded on demand.
const Landing = lazy(() => import('./pages/Landing'));
const Login = lazy(() => import('./pages/Login'));
const Register = lazy(() => import('./pages/Register'));
const Pricing = lazy(() => import('./pages/Pricing'));
const Home = lazy(() => import('./pages/Home'));

// Served under /chart/ behind the main gateway (vite base=/chart/). Router must
// use the same basename so routes ("/", "/app", ...) match under that prefix.
const ROUTER_BASENAME = import.meta.env.BASE_URL.replace(/\/$/, '') || '/';

function App() {
  return (
    <BrowserRouter basename={ROUTER_BASENAME}>
      <Suspense
        fallback={
          <div className="min-h-screen flex items-center justify-center text-gray-400">
            Loading…
          </div>
        }
      >
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/pricing" element={<Pricing />} />
          <Route path="/" element={<Layout />}>
            <Route path="app" element={<Home />} />
          </Route>
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
}

export default App;
