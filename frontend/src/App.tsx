import { NavLink, Route, Routes } from "react-router-dom";
import "./App.css";
import { AssessmentResultPage } from "./routes/AssessmentResultPage";
import { PrecedentsPage } from "./routes/PrecedentsPage";
import { SubmitClaimPage } from "./routes/SubmitClaimPage";

function App() {
  return (
    <div className="app-shell">
      <header className="app-topbar">
        <div className="app-brand">
          <span className="app-brand-mark">CV</span>
          Claim Verification
        </div>
        <nav className="app-nav">
          <NavLink
            to="/"
            end
            className={({ isActive }) => `app-nav-link${isActive ? " active" : ""}`}
          >
            Submit claim
          </NavLink>
          <NavLink
            to="/precedents"
            className={({ isActive }) => `app-nav-link${isActive ? " active" : ""}`}
          >
            Precedents
          </NavLink>
        </nav>
      </header>
      <main className="app-main">
        <Routes>
          <Route path="/" element={<SubmitClaimPage />} />
          <Route path="/assessment" element={<AssessmentResultPage />} />
          <Route path="/precedents" element={<PrecedentsPage />} />
        </Routes>
      </main>
    </div>
  );
}

export default App;
