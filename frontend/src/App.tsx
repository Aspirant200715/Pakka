import { BrowserRouter, Route, Routes } from 'react-router'
import { Backdrop } from './components/Backdrop'
import { LangProvider } from './i18n'
import Home from './pages/Home'
import Join from './pages/Join'
import NotFound from './pages/NotFound'
import Start from './pages/Start'
import Workspace from './pages/Workspace'

export default function App() {
  return (
    <LangProvider>
      <Backdrop />
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/new" element={<Start />} />
          <Route path="/join" element={<Join />} />
          <Route path="/t/:id" element={<Workspace />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </BrowserRouter>
    </LangProvider>
  )
}
