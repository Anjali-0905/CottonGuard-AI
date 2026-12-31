import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import FarmerAuth from './pages/FarmerAuth.jsx'
import ProtectedDashboard from './pages/ProtectedDashboard.jsx'
import DiseaseDetection from './pages/DiseaseDetection.jsx'
import FarmerAdvisory from './pages/FarmerAdvisory'
import CropRisk from './pages/CropRisk'
import NotFound from './pages/NotFound'
import LanguageProvider from './i18n/LanguageProvider'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <LanguageProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<App />} />
          <Route path="/login" element={<FarmerAuth key="login" mode="login" />} />
          <Route path="/register" element={<FarmerAuth key="register" mode="register" />} />
          <Route path="/dashboard" element={<ProtectedDashboard />} />
          <Route path="/detect" element={<DiseaseDetection />} />
          <Route path="/advisory" element={<FarmerAdvisory />} />
          <Route path="/crop-risk" element={<CropRisk />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </BrowserRouter>
    </LanguageProvider>
  </StrictMode>,
)
