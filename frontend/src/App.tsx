import { Link, Route, Routes } from "react-router-dom";
import { AssessmentResultPage } from "./routes/AssessmentResultPage";
import { PrecedentsPage } from "./routes/PrecedentsPage";
import { SubmitClaimPage } from "./routes/SubmitClaimPage";

function App() {
  return (
    <div style={{ padding: 20 }}>
      <nav style={{ marginBottom: 16, display: "flex", gap: 12 }}>
        <Link to="/">Submit</Link>
        <Link to="/precedents">Precedents</Link>
      </nav>
      <Routes>
        <Route path="/" element={<SubmitClaimPage />} />
        <Route path="/assessment" element={<AssessmentResultPage />} />
        <Route path="/precedents" element={<PrecedentsPage />} />
      </Routes>
    </div>
  );
}

export default App;
