import { BrowserRouter, Route, Routes } from 'react-router'
import { LangProvider } from './i18n'
import Home from './pages/Home'
import NotFound from './pages/NotFound'

export default function App() {
  return (
    <LangProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </BrowserRouter>
    </LangProvider>
  )
}
