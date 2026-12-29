import { useEffect } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router'
import { wakeApi } from './api/client'
import { Backdrop } from './components/Backdrop'
import { TourProvider } from './components/Tour'
import { LangProvider } from './i18n'
import Home from './pages/Home'
import Join from './pages/Join'
import NotFound from './pages/NotFound'
import Start from './pages/Start'
import Verify from './pages/Verify'
import Workspace from './pages/Workspace'

export default function App() {
  useEffect(wakeApi, [])
  return (
    <LangProvider>
      <Backdrop />
      <TourProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/new" element={<Start />} />
          <Route path="/join" element={<Join />} />
          <Route path="/t/:id" element={<Workspace />} />
          <Route path="/verify/:publicId" element={<Verify />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </BrowserRouter>
      </TourProvider>
    </LangProvider>
  )
}
