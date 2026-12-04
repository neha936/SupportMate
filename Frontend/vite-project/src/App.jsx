import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { ToastProvider } from './components/common/Toast'
import DashboardLayout from './components/layout/DashboardLayout'
import Customers from './pages/Customers'
import CustomerDetails from './pages/CustomerDetails'
import Dashboard from './pages/Dashboard'
import GmailIntegration from './pages/GmailIntegration'
import KnowledgeBase from './pages/KnowledgeBase'
import Settings from './pages/Settings'
import TicketDetails from './pages/TicketDetails'
import Tickets from './pages/Tickets'

export default function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <Routes>
          <Route element={<DashboardLayout />}>
            <Route index element={<Dashboard />} />
            <Route path="tickets" element={<Tickets />} />
            <Route path="tickets/:id" element={<TicketDetails />} />
            <Route path="customers" element={<Customers />} />
            <Route path="customers/:id" element={<CustomerDetails />} />
            <Route path="gmail" element={<GmailIntegration />} />
            <Route path="knowledge" element={<KnowledgeBase />} />
            <Route path="settings" element={<Settings />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </ToastProvider>
    </BrowserRouter>
  )
}
