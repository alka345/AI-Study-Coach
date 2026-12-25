import { NavLink, Route, Routes, useNavigate } from "react-router-dom";
import ProtectedRoute from "./components/ProtectedRoute.jsx";
import { useAuth } from "./context/AuthContext.jsx";
import About from "./pages/About.jsx";
import Ask from "./pages/Ask.jsx";
import Auth from "./pages/Auth.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import Feedback from "./pages/Feedback.jsx";
import Highlights from "./pages/Highlights.jsx";
import Home from "./pages/Home.jsx";
import Privacy from "./pages/Privacy.jsx";
import Progress from "./pages/Progress.jsx";
import Quiz from "./pages/Quiz.jsx";
import ReviseToday from "./pages/ReviseToday.jsx";
import Search from "./pages/Search.jsx";
import SharedQuiz from "./pages/SharedQuiz.jsx";

export default function App() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();

  const handleSignOut = async () => {
    await signOut();
    navigate("/", { replace: true });
  };

  return (
    <div className="app-shell">
      <header className="site-header">
        <div className="container header-inner">
          <NavLink to="/" className="brand brand-link">
            <span className="brand-badge">EE</span>
            <div>
              <p className="brand-title">AI Study Coach</p>
              <p className="brand-subtitle">GATE EE · Control Systems</p>
            </div>
          </NavLink>

          <nav className="nav" aria-label="Primary">
            {user ? (
              <>
                <NavLink
                  to="/dashboard"
                  className={({ isActive }) => (isActive ? "nav-link active" : "nav-link")}
                >
                  My Notes
                </NavLink>
                <NavLink
                  to="/highlights"
                  className={({ isActive }) => (isActive ? "nav-link active" : "nav-link")}
                >
                  Highlights
                </NavLink>
                <NavLink
                  to="/search"
                  className={({ isActive }) => (isActive ? "nav-link active" : "nav-link")}
                >
                  Search
                </NavLink>
                <NavLink
                  to="/ask"
                  className={({ isActive }) => (isActive ? "nav-link active" : "nav-link")}
                >
                  Ask
                </NavLink>
                <NavLink
                  to="/quiz"
                  className={({ isActive }) => (isActive ? "nav-link active" : "nav-link")}
                >
                  Quiz
                </NavLink>
                <NavLink
                  to="/revise"
                  className={({ isActive }) => (isActive ? "nav-link active" : "nav-link")}
                >
                  Revise
                </NavLink>
                <NavLink
                  to="/progress"
                  className={({ isActive }) => (isActive ? "nav-link active" : "nav-link")}
                >
                  Progress
                </NavLink>
                <button type="button" className="nav-link nav-button" onClick={handleSignOut}>
                  Log out
                </button>
              </>
            ) : (
              <>
                <NavLink
                  to="/"
                  end
                  className={({ isActive }) => (isActive ? "nav-link active" : "nav-link")}
                >
                  Home
                </NavLink>
                <NavLink
                  to="/about"
                  className={({ isActive }) => (isActive ? "nav-link active" : "nav-link")}
                >
                  About
                </NavLink>
                <NavLink
                  to="/auth"
                  className={({ isActive }) => (isActive ? "nav-link active" : "nav-link")}
                >
                  Sign in
                </NavLink>
              </>
            )}
          </nav>
        </div>
      </header>

      <main className="container main-content">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/about" element={<About />} />
          <Route path="/auth" element={<Auth />} />
          <Route path="/privacy" element={<Privacy />} />
          <Route path="/shared-quiz/:shareToken" element={<SharedQuiz />} />
          <Route
            path="/feedback"
            element={
              <ProtectedRoute>
                <Feedback />
              </ProtectedRoute>
            }
          />
          <Route
            path="/dashboard"
            element={
              <ProtectedRoute>
                <Dashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/highlights"
            element={
              <ProtectedRoute>
                <Highlights />
              </ProtectedRoute>
            }
          />
          <Route
            path="/search"
            element={
              <ProtectedRoute>
                <Search />
              </ProtectedRoute>
            }
          />
          <Route
            path="/ask"
            element={
              <ProtectedRoute>
                <Ask />
              </ProtectedRoute>
            }
          />
          <Route
            path="/quiz"
            element={
              <ProtectedRoute>
                <Quiz />
              </ProtectedRoute>
            }
          />
          <Route
            path="/revise"
            element={
              <ProtectedRoute>
                <ReviseToday />
              </ProtectedRoute>
            }
          />
          <Route
            path="/progress"
            element={
              <ProtectedRoute>
                <Progress />
              </ProtectedRoute>
            }
          />
          <Route
            path="*"
            element={
              <section className="card">
                <h1>Page not found</h1>
                <p className="muted">We could not find the page you were looking for.</p>
                <NavLink to="/" className="button">
                  Back to Home
                </NavLink>
              </section>
            }
          />
        </Routes>
      </main>

      <footer className="site-footer">
        <div className="container footer-inner">
          <p className="muted small" style={{ margin: 0 }}>
            AI Study Coach — Study assistant for GATE EE aspirants (18+).
          </p>
          <div className="footer-links">
            <NavLink to="/privacy" className="small muted">
              Privacy Policy
            </NavLink>
            {user && (
              <NavLink to="/feedback" className="small muted">
                Send Feedback
              </NavLink>
            )}
          </div>
        </div>
      </footer>
    </div>
  );
}
