import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import Shell from './components/Shell'
import { Skel } from './components/ui'
import Login, { Forgot, Reset } from './pages/Login'

const Dashboard = lazy(() => import('./pages/Dashboard'))
const Usage = lazy(() => import('./pages/Usage'))
const Reports = lazy(() => import('./pages/Reports'))
const Alerts = lazy(() => import('./pages/Alerts'))
const People = lazy(() => import('./pages/People'))
const Providers = lazy(() => import('./pages/Providers'))
const Plans = lazy(() => import('./pages/Plans'))
const Audit = lazy(() => import('./pages/Audit'))
const MyUsage = lazy(() => import('./pages/MyUsage'))
const MyKeys = lazy(() => import('./pages/MyKeys'))
const MyAlerts = lazy(() => import('./pages/MyAlerts'))
const Playground = lazy(() => import('./pages/Playground'))
const Profile = lazy(() => import('./pages/Profile'))

const Loading = () => <div style={{ padding: '40px 0', display: 'grid', gap: 14 }}><Skel w="30%" h={30} /><Skel w="60%" /><Skel h={220} /></div>

export default function App() {
  const { user, ready, isAdmin, isViewer } = useAuth()
  if (!ready) return <Loading />
  if (!user) return (
    <Routes>
      <Route path="/forgot-password" element={<Forgot />} />
      <Route path="/reset-password" element={<Reset />} />
      <Route path="*" element={<Login />} />
    </Routes>
  )
  const home = isAdmin || isViewer ? <Dashboard /> : <Navigate to="/me" replace />
  const adminOnly = (el) => (isAdmin ? el : <Navigate to="/" replace />)
  const staffOnly = (el) => (isAdmin || isViewer ? el : <Navigate to="/me" replace />)
  const memberOnly = (el) => (isViewer ? <Navigate to="/" replace /> : el)
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route element={<Shell />}>
          <Route index element={home} />
          <Route path="usage" element={staffOnly(<Usage />)} />
          <Route path="reports" element={staffOnly(<Reports />)} />
          <Route path="alerts" element={adminOnly(<Alerts />)} />
          <Route path="people" element={adminOnly(<People />)} />
          <Route path="providers" element={adminOnly(<Providers />)} />
          <Route path="plans" element={adminOnly(<Plans />)} />
          <Route path="audit" element={adminOnly(<Audit />)} />
          <Route path="me" element={memberOnly(<MyUsage />)} />
          <Route path="keys" element={memberOnly(<MyKeys />)} />
          <Route path="my-alerts" element={memberOnly(<MyAlerts />)} />
          <Route path="playground" element={memberOnly(<Playground />)} />
          <Route path="profile" element={<Profile />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </Suspense>
  )
}
